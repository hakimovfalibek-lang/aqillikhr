"""Modul 16: avtonom hisobot agenti. Raqamlar aniqligi, jadval, navbat, ruxsat, kanallar mosligi, AI tekshiruvi."""
import io
import json
import re
import threading
import uuid
from datetime import datetime, time, timedelta
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from conftest import _HASH, PASSWORD, at, send
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pypdf import PdfReader
from sqlalchemy import func, select, text, update

from app import models as m
from app.config import get_settings
from app.db import Base, SessionLocal, engine
from app.main import app
from app.orgsettings import org_settings
from app.services import demo, events, finance, watchdog
from app.services.reports import ai, collect, jobs, narrate, pdf, xlsx
from app.services.reports.schema import METRICS, change, show
from app.services.reports.view import FULL, audience, digest, telegram, view
from app.timeutil import TASHKENT, day_bounds, local, now, today

V = "/api/v1"
R = V + "/reports"


def make(db, org, kind="daily", start=None, end=None, **kw) -> m.Report:
    s, e = day_bounds(today() - timedelta(days=1))
    r = jobs.enqueue(db, org.id, kind, start or s, end or e, trigger=kw.pop("trigger", "schedule"), key=kw.pop("key", str(uuid.uuid4())), **kw)
    db.commit()
    assert jobs.process(r.id) == "validated", db.get(m.Report, r.id, populate_existing=True).last_error
    db.refresh(r)
    return r


def value(r: m.Report, key: str, scope="all"):
    return r.data["scopes"][scope]["metrics"][key]["value"]


def previous(r: m.Report, key: str):
    x = r.data["scopes"]["all"]["metrics"][key]
    return x["previous"] if x["comparable"] else None


def pdf_text(b: bytes) -> str:
    return re.sub(r"\s+", " ", " ".join(p.extract_text() for p in PdfReader(io.BytesIO(b)).pages).replace("\u00a0", " "))


def squash(s) -> str:
    return re.sub(r"\s+", "", str(s))


def member(db, org, role: str) -> TestClient:
    u = m.User(email=f"{role}@demo.uz", full_name=f"{role.title()} Demo", password_hash=_HASH)
    db.add(u)
    db.flush()
    db.add(m.Membership(org_id=org.id, user_id=u.id, role=role))
    db.commit()
    c = TestClient(app, raise_server_exceptions=False)
    c.headers["X-CSRF-Token"] = c.post(V + "/auth/login", json={"email": f"{role}@demo.uz", "password": PASSWORD}).json()["csrf_token"]
    c.uid = u.id
    return c


def ev(db, w, when: datetime, category="person_appeared", key=None, **kw) -> m.Event:
    org = db.get(m.Organization, w.org.id)
    e, _, _ = events.ingest(db, org, camera_ref=kw.pop("cam", "CAM-01"), text=kw.pop("matn", "Odam paydo bo'ldi (2 kishi)"), occurred_at=when, key=key or str(uuid.uuid4()), source="api", category=category, **kw)
    db.commit()
    return e


def backdate(db, w) -> None:
    db.execute(update(m.EventHistory).where(m.EventHistory.org_id == w.org.id).values(created_at=select(m.Event.occurred_at).where(m.Event.id == m.EventHistory.event_id).scalar_subquery()))
    db.commit()


def link(db, w, role: str, chat: int, sev="info") -> None:
    db.add(m.TelegramRecipient(org_id=w.org.id, chat_id=chat, user_id=w.users[role].id, display_name=role, source="link", min_severity=sev))
    db.commit()


# ---------- aniq raqamlar ----------
def test_daily_figures_match_records_exactly(a, db):
    for d in (1, 2):    # kecha va undan oldingi kun
        for h in ([9, 10, 23] if d == 1 else [9]):
            ev(db, a, at(h, days_ago=d))
        ev(db, a, at(11, days_ago=d), "vehicle_detected", matn="Transport")
    z = ev(db, a, at(12), "zone_breach", matn="Zona")
    ev(db, a, at(3, days_ago=3))
    backdate(db, a)
    oc = a.client()
    assert oc.post(f"{V}/events/{z.id}/status", json={"status": "under_review", "note": "Ko‘ryapman", "version": 1}).status_code == 200
    db.execute(update(m.EventHistory).where(m.EventHistory.event_id == z.id, m.EventHistory.action == "status").values(created_at=at(13)))
    for d, h, mi in ((1, 8, 25), (2, 8, 0)):
        assert oc.post(V + "/attendance", json={"employee_id": str(a.emp.id), "check_in_at": at(h, mi, d).isoformat(), "check_out_at": at(19, 0, d).isoformat(), "reason": "Sinov yozuvi"}).status_code == 201
    r = make(db, a.org)
    assert (value(r, "people"), value(r, "vehicles"), value(r, "zone")) == (6, 1, 1)          # 3 hodisa × 2 kishi
    n = db.scalar(select(func.count()).select_from(m.Event).where(m.Event.org_id == a.org.id, m.Event.is_incident, m.Event.occurred_at.between(at(0), at(23, 59))))
    assert value(r, "incidents") == n and value(r, "reviewed") == 1 and value(r, "critical") >= 1
    assert (value(r, "present"), value(r, "late"), value(r, "absent")) == (1, 1, 0) and value(r, "overtime") == "2.0"
    assert previous(r, "people") == 2 and previous(r, "vehicles") == 1 and previous(r, "late") == 0
    assert any("ulanmagan" in g for g in view(r, FULL)["gaps"]) and not any("Daromad" in g for g in view(r, audience("manager", [], None))["gaps"])
    # Haqiqiy tashkilotda moliya ulanmagani ochiq aytiladi, nol deb ko'rsatilmaydi
    assert "revenue" not in r.data["scopes"]["all"]["metrics"] and "safety" not in r.data["scopes"]["all"]["metrics"]
    assert any("ulanmagan" in g["text"] for g in r.data["gaps"]) and any("modeli yo‘q" in g["text"] for g in r.data["gaps"])
    assert len(r.data["checks"]) >= 8 and r.digest == digest(r.data, r.narrative)


def test_period_end_is_exclusive_and_later_records_do_not_change_the_snapshot(a, db):
    s, _ = day_bounds(today() - timedelta(days=1))
    ev(db, a, at(19, 59)), ev(db, a, at(20, 0))
    r = make(db, a.org, start=s, end=s + timedelta(hours=20))
    assert value(r, "people") == 2 and "20:00 gacha" in r.data["period"]["label"]
    ev(db, a, at(18))
    before = r.digest
    db.refresh(r)
    assert value(r, "people") == 2 and r.digest == before
    # Bazaning o'zi ham o'zgartirishga ruxsat bermaydi
    for col in ("data", "narrative"):
        with pytest.raises(Exception, match="immutable"), engine.begin() as c:
            c.execute(text(f"UPDATE reports SET {col} = '{{}}'::jsonb WHERE id = :i"), {"i": r.id})
    # Qayta tuzish yangi nusxa beradi, eskisi joyida qoladi
    new = a.client().post(f"{R}/{r.id}/regenerate", json={}).json()
    assert jobs.run_due() == 1
    n = db.get(m.Report, uuid.UUID(new["id"]))
    assert value(n, "people") == 4 and n.replaces_id == r.id and db.get(m.Report, r.id).digest == before


def test_open_incidents_as_of_that_moment(a, db):
    """O'tgan davr hisobotini bugun tuzsa ham, hodisa holati o'sha paytdagidek sanaladi."""
    e = ev(db, a, at(10, days_ago=3), "zone_breach")
    backdate(db, a)
    s, _ = day_bounds(today() - timedelta(days=3))
    org = db.get(m.Organization, a.org.id)
    events.transition(db, e, "resolved", user_id=a.users["owner"].id, note="Yopildi", kind=None, channel="web")
    db.commit()
    assert value(make(db, org, start=s, end=s + timedelta(days=1)), "open") == 1
    assert value(make(db, org, start=day_bounds(today())[0], end=now()), "open") == 0


def test_no_trend_without_history_and_no_percent_from_tiny_base(a, db):
    ev(db, a, at(10)), ev(db, a, at(11), "zone_breach")
    r = make(db, a.org)
    assert previous(r, "zone") is None and any("to‘liq emas" in g["text"] for g in r.data["gaps"])
    t = json.dumps(r.narrative, ensure_ascii=False)
    assert "ko‘paydi" not in t and "nisbatan" not in t
    M = {"zone": {"value": 2, "previous": 1, "comparable": True}}
    assert "%" not in narrate._change_text("zone", change("zone", M["zone"]), M)
    assert change("zone", {"value": 3, "previous": 0, "comparable": True})["pct"] is None
    assert change("revenue", {"value": "110.00", "previous": "100.00", "comparable": False}) is None


def test_weekly_and_monthly_periods_compare_with_the_previous_one(d, db):
    rs = {k: db.scalars(select(m.Report).where(m.Report.org_id == d.org.id, m.Report.kind == k).order_by(m.Report.period_end.desc())).first() for k in ("weekly", "monthly")}
    w, mo = rs["weekly"], rs["monthly"]
    assert local(w.period_start).isoweekday() == 1 and w.period_end - w.period_start == timedelta(days=7)
    assert datetime.fromisoformat(w.data["previous"]["end"]) == w.period_start
    assert local(mo.period_start).day == 1 and local(mo.period_end) == datetime.combine(today().replace(day=1), time(0), tzinfo=TASHKENT)
    E, F = m.Event, m.FinanceEntry
    cnt = lambda x, y: db.scalar(select(func.count()).select_from(E).where(E.org_id == d.org.id, E.category == "vehicle_detected", E.occurred_at >= x, E.occurred_at < y))  # noqa: E731
    money = lambda x, y, k: db.scalar(select(func.coalesce(func.sum(F.amount), 0)).where(F.org_id == d.org.id, F.status == "approved", F.kind == k, F.entry_date >= local(x).date(), F.entry_date < local(y).date()))  # noqa: E731
    for r in (w, mo):
        p0, p1 = (datetime.fromisoformat(r.data["previous"][k]) for k in ("start", "end"))
        assert value(r, "vehicles") == cnt(r.period_start, r.period_end) and previous(r, "vehicles") == cnt(p0, p1)
        assert Decimal(value(r, "revenue")) == money(r.period_start, r.period_end, "income") and Decimal(previous(r, "revenue")) == money(p0, p1, "income")
        assert Decimal(value(r, "net")) == money(r.period_start, r.period_end, "income") - money(r.period_start, r.period_end, "expense")
    # Yakunlanmagan ish haqi davri: xarajat to'liq emas, taqqoslash qilinmaydi
    assert previous(mo, "expenses") is None and Decimal(value(mo, "payroll_total")) > 0 and any("yakunlanmagan" in g["text"] for g in mo.data["gaps"])


def test_mismatching_totals_never_become_a_report(a, db, monkeypatch):
    ev(db, a, at(10))
    real = collect.ops_metrics
    monkeypatch.setattr(collect, "ops_metrics", lambda *x: real(*x) | {"people": 99})
    s, e = day_bounds(today() - timedelta(days=1))
    r = jobs.enqueue(db, a.org.id, "daily", s, e, trigger="schedule", key="k")
    db.commit()
    assert jobs.process(r.id) == "queued"
    db.refresh(r)
    assert r.data is None and "Hisob mos kelmadi" in r.last_error and "99" in r.last_error and r.deliveries == []


# ---------- jadval va navbat ----------
def test_next_run_and_slot_periods_in_tashkent_time():
    S = lambda **k: m.ReportSchedule(**{"minute": 0, "weekday": 1, "month_day": 1, **k})  # noqa: E731
    T = lambda *x: datetime(*x, tzinfo=TASHKENT)  # noqa: E731
    d, w, mo = S(kind="daily", hour=20), S(kind="weekly", hour=9), S(kind="monthly", hour=9)
    assert jobs.next_run(d, T(2026, 12, 23, 19, 59)) == T(2026, 12, 23, 20) and jobs.next_run(d, T(2026, 12, 23, 20)) == T(2026, 12, 24, 20)
    assert jobs.next_run(w, T(2026, 12, 23, 12)) == T(2026, 12, 28, 9) and jobs.next_run(w, T(2026, 12, 28, 9)) == T(2027, 1, 4, 9)
    assert jobs.next_run(mo, T(2026, 12, 23, 12)) == T(2027, 1, 1, 9) and jobs.next_run(mo, T(2027, 1, 1, 8)) == T(2027, 1, 1, 9)
    assert jobs.slot_period("daily", T(2026, 12, 23, 20)) == (T(2026, 12, 23), T(2026, 12, 23, 20))
    assert jobs.slot_period("daily", T(2026, 12, 23, 7)) == (T(2026, 12, 22), T(2026, 12, 23))
    assert jobs.slot_period("weekly", T(2026, 12, 28, 9)) == (T(2026, 12, 21), T(2026, 12, 28))
    assert jobs.slot_period("monthly", T(2027, 3, 1, 9)) == (T(2027, 2, 1), T(2027, 3, 1))
    assert collect.previous("monthly", T(2027, 3, 1), T(2027, 4, 1)) == (T(2027, 2, 1), T(2027, 3, 1))     # uzunligi boshqa oy ham to'liq olinadi
    assert collect.previous("daily", T(2026, 12, 23), T(2026, 12, 23, 20)) == (T(2026, 12, 22), T(2026, 12, 22, 20))


def test_schedule_fires_alone_and_catches_up_after_downtime(a, db):
    link(db, a, "director", 77)
    jobs.ensure_schedules(db, a.org.id)
    db.commit()
    S = m.ReportSchedule
    s = db.scalars(select(S).where(S.org_id == a.org.id, S.kind == "daily")).one()
    assert (s.hour, s.enabled) == (20, True) and s.next_run_at > now()
    with SessionLocal() as x:
        assert jobs.tick(x) == 0
    s.next_run_at = at(20, days_ago=9)      # server to'qqiz kun o'chiq turgan
    db.commit()
    with SessionLocal() as x:
        assert jobs.tick(x) == 3            # oxirgi uchtasi tiklanadi, qolgani uchun xabar yog'ilmaydi
    with SessionLocal() as x:
        assert jobs.tick(x) == 0
    assert jobs.run_due() == 3
    rs = db.scalars(select(m.Report).where(m.Report.org_id == a.org.id).order_by(m.Report.period_start)).all()
    assert [local(r.period_start).date() for r in rs] == [today() - timedelta(days=k) for k in (3, 2, 1)] and all(r.status == "validated" and r.trigger == "schedule" for r in rs)
    db.refresh(s)
    assert s.next_run_at > now() and local(s.next_run_at).hour == 20
    # Hech kim so'ramagan, hammasi Telegram navbatida
    assert db.scalar(select(func.count()).select_from(m.Notification).where(m.Notification.kind == "report", m.Notification.status == "queued")) == 3


def test_parallel_workers_do_not_duplicate(a, db):
    link(db, a, "owner", 5)
    jobs.ensure_schedules(db, a.org.id)
    for kind, h in (("daily", 20), ("weekly", 9), ("monthly", 9)):
        db.execute(update(m.ReportSchedule).where(m.ReportSchedule.org_id == a.org.id, m.ReportSchedule.kind == kind).values(next_run_at=at(h)))
    db.commit()
    made, done = [], []

    def tick():
        with SessionLocal() as x:
            made.append(jobs.tick(x))
    ts = [threading.Thread(target=tick) for _ in range(6)]
    [t.start() for t in ts], [t.join() for t in ts]
    total = db.scalar(select(func.count()).select_from(m.Report).where(m.Report.org_id == a.org.id))
    assert sum(made) == total == 3       # kunlik, haftalik, oylik: bittadan
    ts = [threading.Thread(target=lambda: done.append(jobs.run_due())) for _ in range(5)]
    [t.start() for t in ts], [t.join() for t in ts]
    assert sum(done) == 3 and db.scalar(select(func.count()).select_from(m.Notification).where(m.Notification.kind == "report")) == 3


def test_crash_midway_is_recovered_once(a, db):
    link(db, a, "owner", 5)
    s, e = day_bounds(today() - timedelta(days=1))
    r = jobs.enqueue(db, a.org.id, "daily", s, e, trigger="schedule", key="k")
    db.commit()
    assert jobs.claim() == r.id          # ishchi oldi va o'chib qoldi
    assert jobs.claim() is None          # muddat ichida boshqa hech kim olmaydi
    later = now() + jobs.lease() + timedelta(seconds=1)
    assert jobs.claim(later) == r.id
    assert jobs.process(r.id) == "validated" and jobs.process(r.id) == "validated"      # kechikkan birinchi ishchi ham tugatsa
    db.refresh(r)
    assert r.attempts == 2 and db.scalar(select(func.count()).select_from(m.Notification).where(m.Notification.report_id == r.id)) == 1
    assert sorted(x.channel for x in r.deliveries if x.status != "not_linked") == ["pdf", "telegram", "website", "xlsx"]


def test_failures_back_off_then_surface(a, db, monkeypatch):
    r = jobs.enqueue(db, a.org.id, "daily", *day_bounds(today() - timedelta(days=1)), trigger="schedule", key="k")
    db.commit()
    monkeypatch.setattr(collect, "collect", lambda *x, **k: (_ for _ in ()).throw(RuntimeError("maxfiy matn")))
    waits = []
    for i in range(jobs.MAX_TRIES):
        t = now()
        assert jobs.claim(t + timedelta(hours=1)) == r.id
        st = jobs.process(r.id)
        db.refresh(r)
        waits.append(round((r.next_attempt_at - now()).total_seconds()))
    assert st == "failed" and waits[:4] == sorted(waits[:4]) and waits[0] >= 28 and "maxfiy" not in r.last_error
    c = a.client()
    assert c.get(R + "/summary").json()["failed"] == 1 and any(x["title"].startswith("Hisobot tuzilmadi") for x in c.get(V + "/alerts").json()["items"])
    assert a.client("manager").get(f"{R}/{r.id}").status_code == 404       # tayyor bo'lmagani boshqalarga ko'rinmaydi
    monkeypatch.undo()
    assert c.post(f"{R}/{r.id}/regenerate", json={}).json()["id"] == str(r.id) and jobs.run_due() == 1 and c.get(f"{R}/{r.id}").json()["status"] == "validated"


def test_schedule_and_rules_settings(a, db):
    c = a.client("director")
    s = c.get(R + "/settings").json()
    assert [(x["kind"], x["hour"], x["enabled"]) for x in s["schedules"]] == [("daily", 20, True), ("weekly", 9, True), ("monthly", 9, True)]
    r = c.put(R + "/schedules", json={"kind": "weekly", "enabled": True, "hour": 7, "minute": 30, "weekday": 5, "telegram": False, "attach_pdf": False})
    t = local(datetime.fromisoformat(r.json()["next_run_at"]))
    assert (t.isoweekday(), t.hour, t.minute) == (5, 7, 30) and t > now()
    assert c.put(R + "/schedules", json={"kind": "weekly", "enabled": True, "hour": 25, "minute": 0}).status_code == 422
    c.put(R + "/schedules", json={"kind": "daily", "enabled": False, "hour": 20, "minute": 0})
    db.execute(update(m.ReportSchedule).where(m.ReportSchedule.org_id == a.org.id, m.ReportSchedule.kind == "daily").values(next_run_at=at(20)))
    db.commit()
    with SessionLocal() as x:
        assert jobs.tick(x) == 0
    # Eski mijoz sozlamani yangi maydonlarsiz yuborsa ham kritik qoidalar joyida qoladi
    rules = {**s["rules"], "alert_cooldown_minutes": 5}
    assert c.put(R + "/rules", json=rules).status_code == 200
    o = c.get(V + "/organization").json()
    old = {k: v for k, v in o["settings"].items() if not k.startswith(("alert_", "ai_"))}
    assert c.put(V + "/organization", json={"name": o["name"], "settings": old}).json()["settings"]["alert_cooldown_minutes"] == 5
    for role in ("manager", "hr", "accountant"):
        x = a.client(role)
        assert x.get(R + "/settings").status_code == x.put(R + "/rules", json=rules).status_code == x.post(R, json={"kind": "daily"}).status_code == 403


# ---------- kritik ogohlantirish ----------
def crit(db, w) -> list[m.Report]:
    db.expire_all()
    return list(db.scalars(select(m.Report).where(m.Report.org_id == w.org.id, m.Report.kind == "critical").order_by(m.Report.number)))


def test_critical_rules_cooldown_and_dedupe(a, db):
    w2 = m.Camera(org_id=a.org.id, code="CAM-02", name="Ikkinchi", warehouse_id=a.wh.id)
    db.add(w2)
    db.commit()
    t = now()
    e = ev(db, a, t, "zone_breach", key="bir")
    assert [r.rule for r in crit(db, a)] == ["zone"] and crit(db, a)[0].event_id == e.id
    ev(db, a, t, "zone_breach", key="bir")                                       # aynan o'sha hodisa qayta keldi
    ev(db, a, t + timedelta(seconds=30), "zone_breach")                          # o'sha kamera, takror oralig'i ichida
    assert len(crit(db, a)) == 1 and crit(db, a)[0].suppressed == 1
    ev(db, a, t + timedelta(seconds=31), "zone_breach", cam="CAM-02")            # boshqa kamera: alohida
    assert [r.rule for r in crit(db, a)] == ["zone", "zone"]
    ev(db, a, t + timedelta(seconds=50), "zone_breach")                          # soat ichida uchinchisi: takrorlanish signali
    assert [r.rule for r in crit(db, a)] == ["zone", "zone", "safety"]
    ev(db, a, t + timedelta(seconds=60), "zone_breach")
    assert len(crit(db, a)) == 3
    ev(db, a, t - timedelta(hours=5), "zone_breach", cam="CAM-02")               # uzilishdan keyin kelgan eski hodisa
    assert len(crit(db, a)) == 3
    assert jobs.run_due() == 3 and all(r.status == "validated" for r in crit(db, a))
    r, _, s = crit(db, a)
    assert r.data["event"]["number"] == e.number and r.data["groups"] == ["ops"] and "finance" not in r.data
    o = {x["metric"]: x for x in s.narrative["all"][0]["observations"]}
    assert "bir soat ichida 3 ta" in o["same_hour"]["text"] and o["same_week"]["evidence"]["period"] == "Hodisagacha yetti kun"     # dalil o'z oralig'ini aytadi, hisobot davrini emas


def test_report_failure_never_loses_the_event(a, db, monkeypatch):
    monkeypatch.setattr(jobs, "_critical", lambda *x, **k: 1 / 0)
    e = ev(db, a, now(), "zone_breach")
    assert db.get(m.Event, e.id).severity and crit(db, a) == []


def test_discrepancy_threshold_camera_loss_and_switches(a, db):
    qty = lambda n: ev(db, a, now(), "goods_movement", matn="Tovar", direction="outgoing", object_count=Decimal(n), product_code="Q-1")  # noqa: E731
    org = db.get(m.Organization, a.org.id)
    org.settings = {**org_settings(org).model_dump(mode="json"), "alert_critical": False, "alert_discrepancy_qty": 5}
    db.commit()
    qty(4)
    assert crit(db, a) == []
    qty(5)
    assert [r.rule for r in crit(db, a)] == ["discrepancy"]
    db.execute(update(m.Camera).where(m.Camera.id == a.cam.id).values(last_frame_at=now() - timedelta(minutes=6), capture_ok=True))
    db.commit()
    assert watchdog.run() == 1 and watchdog.run() == 0
    assert [r.rule for r in crit(db, a)] == ["discrepancy", "camera"]
    org = db.get(m.Organization, a.org.id)
    org.settings = {**org.settings, "alert_zone": False, "alert_safety_count": 0}
    db.commit()
    [ev(db, a, now(), "zone_breach") for _ in range(4)]
    assert len(crit(db, a)) == 2


def test_single_event_sends_one_telegram_message_not_two(a, db):
    link(db, a, "owner", 11), link(db, a, "manager", 12, "critical")
    bot = a.key("bot")
    a.client()
    ev(db, a, now(), "zone_breach", matn="Zona buzildi")
    jobs.run_due()
    N = m.Notification
    ns = db.scalars(select(N).where(N.org_id == a.org.id)).all()
    assert [n.kind for n in ns] == ["event"]                      # hisobot shu xabarga bog'lanadi, ikkinchisi yuborilmaydi
    r = crit(db, a)[0]
    c = a.client()
    tg = lambda: [x for x in c.get(f"{R}/{r.id}").json()["deliveries"] if x["channel"] == "telegram" and x["status"] != "not_linked"]  # noqa: E731
    assert [(x["status"], x["recipient"]) for x in tg()] == [("queued", "Owner alfa")]      # menejer faqat yuqori darajani tanlagan
    x = c.post(V + "/bot/notifications/lease", headers=bot, json={}).json()["items"][0]
    c.post(f"{V}/bot/notifications/{x['id']}/result", headers=bot, json={"ok": True, "message_id": 9})
    assert tg()[0]["status"] == "delivered"
    # Takrorlanish signali o'z xabarini yuboradi
    ev(db, a, now(), "zone_breach"), ev(db, a, now(), "zone_breach")
    jobs.run_due()
    assert db.scalar(select(func.count()).select_from(N).where(N.org_id == a.org.id, N.kind == "report")) == 1


# ---------- ruxsatlar ----------
SECRET_FIN = ("daromad", "xarajat", "foyda", "moliya")


def test_role_matrix_on_every_channel(d, db):
    r = db.scalars(select(m.Report).where(m.Report.org_id == d.org.id, m.Report.kind == "monthly")).one()
    D = {role: member(db, d.org, role) for role in ("director", "manager", "hr", "accountant", "viewer")}
    want = {"director": {"ops", "docs", "workforce", "finance", "payroll"}, "manager": {"ops", "docs", "workforce"}, "hr": {"workforce"}, "accountant": {"finance", "payroll"}}
    sheets = {"director": {"Daromad", "Xarajat", "Sexlar", "Omborlar", "Ish haqi", "Davomat", "Kamera qaydlari", "Hodisalar"}, "manager": {"Sexlar", "Omborlar", "Davomat", "Kamera qaydlari", "Hodisalar"}, "hr": {"Sexlar", "Omborlar", "Davomat"}, "accountant": {"Daromad", "Xarajat", "Sexlar", "Omborlar", "Ish haqi"}}
    money = [show(k, value(r, k)) for k in ("revenue", "expenses", "net", "payroll_total")]
    names = [x["name"] for x in r.data["payroll"]["employees"]]
    for role, groups in want.items():
        c = D[role]
        v = c.get(f"{R}/{r.id}").json()["report"]
        assert {g["key"] for g in v["groups"]} == groups and {x["group"] for x in v["metrics"]} <= groups and {o["group"] for o in v["observations"]} <= groups
        assert ("finance" in v) == ("finance" in groups) and ("payroll" in v) == ("payroll" in groups) and ("incidents" in v) == ("ops" in groups)
        raw = c.get(f"{R}/{r.id}").text
        p = pdf_text(c.get(f"{R}/{r.id}/pdf").content)
        wb = load_workbook(io.BytesIO(c.get(f"{R}/{r.id}/xlsx").content))
        x = " ".join(str(cell.value) for ws in wb for row in ws.iter_rows() for cell in row if cell.value is not None)
        t = c.get(f"{R}/{r.id}/telegram").json()["text"]
        assert set(wb.sheetnames) - {"Xulosa", "AI kuzatuvlari"} == sheets[role]
        for blob in (raw, p, x, t):
            low = blob.lower()
            if "finance" not in groups:
                assert not any(w in low for w in SECRET_FIN) and not any(squash(s) in squash(blob) for s in money), (role, blob[:300])
            if "payroll" not in groups:
                assert "ish haqi" not in low and "maosh" not in low
            if "ops" not in groups:
                assert "zona" not in low and "№" not in blob.replace('"№"', "")
        if role == "accountant":     # hisobchi davomat hisobotini emas, ish haqi varag'ini oladi
            assert names[0] in x and "Davomat" not in wb.sheetnames
        assert c.post(f"{R}/{r.id}/regenerate", json={}).status_code == (201 if role == "director" else 403)
    v = D["viewer"]
    for path in ("", "/summary", f"/{r.id}", f"/{r.id}/pdf", f"/{r.id}/xlsx", f"/{r.id}/telegram"):
        assert v.get(R + path).status_code == 403
    # Alohida ruxsat berilgan kuzatuvchi: faqat operatsion qism
    assert D["director"].put(f"{R}/people/{v.uid}", json={"access": True}).status_code == 200
    assert {g["key"] for g in v.get(f"{R}/{r.id}").json()["report"]["groups"]} == {"ops", "docs", "workforce"} and "reports.view" in v.get(V + "/auth/me").json()["permissions"]
    # Ruxsatni olib qo'yish darhol ishlaydi
    assert D["director"].put(f"{R}/people/{D['manager'].uid}", json={"access": False}).status_code == 200
    assert D["manager"].get(f"{R}/{r.id}/pdf").status_code == 403
    # Rol almashsa, eski hisobot ham yangi rol bilan ochiladi
    db.execute(update(m.Membership).where(m.Membership.user_id == D["accountant"].uid).values(role="hr"))
    db.commit()
    assert D["accountant"].get(f"{R}/{r.id}").json()["report"]["scope"]["role"] == "HR menejer"
    # Faqat o'z turlari ro'yxatda va bildirishnomada
    assert D["director"].post(R, json={"kind": "financial", "date_from": str(today() - timedelta(days=30)), "date_to": str(today())}).status_code == 201
    jobs.run_due()
    assert "financial" not in {x["kind"] for x in D["hr"].get(R, params={"page_size": 100}).json()["items"]} and D["hr"].get(R, params={"kind": "financial"}).json()["total"] == 0
    assert not any("Moliyaviy" in x["title"] for x in D["hr"].get(V + "/alerts").json()["items"])


def test_manager_sees_only_assigned_units(a, db):
    wh2 = m.Warehouse(org_id=a.org.id, code="B", name="Ombor B", work_start=time(8), work_end=time(19), work_days=[1, 2, 3, 4, 5, 6, 7])
    db.add(wh2)
    db.flush()
    db.add(m.Camera(org_id=a.org.id, code="CAM-B", name="B kamera", warehouse_id=wh2.id))
    for w in (db.get(m.Warehouse, a.wh.id), wh2):
        finance.sync_unit(db, w)
    db.commit()
    U = {u.name: u.id for u in db.scalars(select(m.FinanceUnit).where(m.FinanceUnit.org_id == a.org.id))}
    ev(db, a, at(9)), ev(db, a, at(10), cam="CAM-B"), ev(db, a, at(11), cam="CAM-B")
    ev(db, a, at(22), cam="CAM-B")
    mgr, own = a.client("manager"), a.client()
    old = make(db, a.org, key="oldin")
    both = [str(U["Ombor A"]), str(U["Ombor B"])]
    assert own.put(f"{R}/people/{a.users['manager'].id}", json={"units": both}).status_code == 200
    assert mgr.get(f"{R}/{old.id}").status_code == 409 and mgr.get(R).status_code == 200      # ikki omborning birgalikdagi hisobi u paytda yo'q edi: butun tashkilotniki o'rniga ko'rsatilmaydi
    assert own.put(f"{R}/people/{a.users['manager'].id}", json={"units": [str(U["Ombor A"])]}).status_code == 200
    assert {x["key"]: x["value"] for x in mgr.get(f"{R}/{old.id}").json()["report"]["metrics"]}["people"] == 2     # eski nusxada ham faqat o'z ombori
    r = make(db, a.org)
    v = mgr.get(f"{R}/{r.id}").json()["report"]
    M = {x["key"]: x["value"] for x in v["metrics"]}
    assert M["people"] == 2 and next(x["value"] for x in own.get(f"{R}/{r.id}").json()["report"]["metrics"] if x["key"] == "people") == 8
    assert [u["name"] for u in v["units"]] == ["Ombor A"] and v["scope"]["units"] == ["Ombor A"]
    for blob in (mgr.get(f"{R}/{r.id}").text, pdf_text(mgr.get(f"{R}/{r.id}/pdf").content), " ".join(str(c.value) for ws in load_workbook(io.BytesIO(mgr.get(f"{R}/{r.id}/xlsx").content)) for row in ws.iter_rows() for c in row)):
        assert "Ombor B" not in blob and "B kamera" not in blob
    # Boshqa omborning kritik hisoboti umuman yo'q
    ev(db, a, now(), "zone_breach", cam="CAM-B"), ev(db, a, now(), "zone_breach")
    jobs.run_due()
    c1, c2 = crit(db, a)
    assert mgr.get(f"{R}/{c1.id}").status_code == mgr.get(f"{R}/{c1.id}/pdf").status_code == 404 and mgr.get(f"{R}/{c2.id}").status_code == 200
    assert [x["id"] for x in mgr.get(R, params={"kind": "critical"}).json()["items"]] == [str(c2.id)] and own.get(R, params={"kind": "critical"}).json()["total"] == 2
    # Egaga bo'linma cheklovi ta'sir qilmaydi
    own.put(f"{R}/people/{a.users['owner'].id}", json={"units": [str(U['Ombor A'])]})
    assert own.get(f"{R}/{r.id}").json()["report"]["scope"]["units"] == []


def test_tenant_isolation_and_bad_input(a, b, db):
    ev(db, b, at(9))
    link(db, b, "owner", 9)
    r = make(db, b.org)
    did = next(x.id for x in r.deliveries if x.channel == "pdf")
    c = a.client()
    for method, path, body in (("GET", "", None), ("GET", "/pdf", None), ("GET", "/xlsx", None), ("GET", "/telegram", None), ("POST", "/regenerate", {}), ("POST", f"/deliveries/{did}/retry", {})):
        assert c.request(method, f"{R}/{r.id}{path}", json=body).status_code == 404
    mine = make(db, a.org)
    assert c.post(f"{R}/{mine.id}/deliveries/{did}/retry").status_code == 404
    assert c.put(f"{R}/people/{b.users['manager'].id}", json={}).status_code == 404 and c.get(R).json()["total"] == 1
    fu = finance.sync_unit(db, db.get(m.Warehouse, b.wh.id)) or db.scalars(select(m.FinanceUnit).where(m.FinanceUnit.org_id == b.org.id)).first()
    db.commit()
    assert c.put(f"{R}/people/{a.users['manager'].id}", json={"units": [str(fu.id)]}).status_code == 404
    bk = a.key("bot")
    n = db.scalars(select(m.Notification).where(m.Notification.report_id == r.id)).one()
    assert c.get(f"{V}/bot/notifications/{n.id}/pdf", headers=bk).status_code == 404
    for body in ({"kind": "critical"}, {"kind": "financial"}, {"kind": "warehouse", "date_from": "2026-05-02", "date_to": "2026-05-01"}, {"kind": "warehouse", "date_from": "2020-01-01", "date_to": "2026-05-01"}, {"kind": "daily", "date_to": str(today() + timedelta(days=2))}):
        assert c.post(R, json=body).status_code == 422, body
    assert c.get(R, params={"q": "%' OR 1=1 --"}).json()["total"] == 0 and TestClient(app).get(f"{R}/{r.id}/pdf").status_code == 401
    assert c.post(f"{R}/demo/critical", json={}).status_code == 403
    # Direktor egasining ruxsatini o'zgartira olmaydi
    assert a.client("director").put(f"{R}/people/{a.users['owner'].id}", json={"access": False}).status_code == 403


# ---------- Telegram ----------
def test_telegram_is_role_specific_and_rechecked_at_send_time(a, db):
    for i, role in enumerate(("owner", "manager", "hr", "accountant", "viewer"), 1):
        link(db, a, role, i)
    db.add(m.TelegramRecipient(org_id=a.org.id, chat_id=99, display_name="Eski kod", source="legacy_code"))
    db.commit()
    ev(db, a, at(9))
    own, bot = a.client(), a.key("bot")
    own.put(f"{R}/people/{a.users['hr'].id}", json={"kinds": ["weekly"]})
    r = make(db, a.org)
    D = {x["recipient"]: x["status"] for x in own.get(f"{R}/{r.id}").json()["deliveries"] if x["channel"] == "telegram"}
    # Kuzatuvchi, kod bilan ulangan eski chat, haftalikni tanlagan HR va (haqiqiy tashkilotda moliya yo'q) hisobchi faqat ish haqi oladi
    assert D == {"Owner alfa": "queued", "Manager alfa": "queued", "Director alfa": "not_linked", "Accountant alfa": "queued"}
    own.put(f"{R}/people/{a.users['manager'].id}", json={"access": False})            # navbatda turganda ruxsat olindi
    items = {x["chat_id"]: x for x in own.post(V + "/bot/notifications/lease", headers=bot, json={"limit": 50}).json()["items"] if x["kind"] == "report"}
    assert set(items) == {1, 4} and items[1]["attach_pdf"] and items[1]["url"] == f"https://hr.example.uz/ai-hisobotlar/{r.id}" and items[1]["event_id"] is None
    assert "Kun davomida" in items[1]["text"] and "Hodisalar:" not in items[4]["text"] and len(items[1]["text"]) <= 1024
    p = own.get(f"{V}/bot/notifications/{items[1]['id']}/pdf", headers=bot)
    assert p.content[:5] == b"%PDF-" and p.headers["cache-control"] == "no-store" and "Muhim hodisalar" in pdf_text(p.content)
    assert "Muhim hodisalar" not in pdf_text(own.get(f"{V}/bot/notifications/{items[4]['id']}/pdf", headers=bot).content)
    assert own.get(f"{V}/bot/notifications/{items[1]['id']}/pdf", headers=a.key("ingest")).status_code == 401
    own.post(f"{V}/bot/notifications/{items[1]['id']}/result", headers=bot, json={"ok": True, "message_id": 5})
    own.post(f"{V}/bot/notifications/{items[4]['id']}/result", headers=bot, json={"ok": False, "error": "bot was blocked", "permanent": True})
    assert own.get(f"{V}/bot/notifications/{items[1]['id']}/pdf", headers=bot).status_code == 404       # yetkazilgach fayl yo'li yopiladi
    full = own.get(f"{R}/{r.id}").json()
    D = {x["recipient"]: x for x in full["deliveries"] if x["channel"] == "telegram"}
    assert D["Owner alfa"]["status"] == "delivered" and D["Accountant alfa"]["status"] == "failed" and D["Manager alfa"]["status"] == "cancelled"
    assert full["status"] == "validated" and {x["status"] for x in full["deliveries"] if x["channel"] != "telegram"} == {"published", "generated"}
    # Qayta yuborish: faqat muvaffaqiyatsiz kanal
    assert own.post(f"{R}/{r.id}/deliveries/{D['Owner alfa']['id']}/retry").status_code == 409
    assert own.post(f"{R}/{r.id}/deliveries/{D['Accountant alfa']['id']}/retry").json()["status"] == "queued"
    assert own.get(R, params={"delivery": "queued"}).json()["total"] == 1
    # Boshqa rol qabul qiluvchilar ro'yxatini ko'rmaydi
    assert [x["recipient"] for x in a.client("accountant").get(f"{R}/{r.id}").json()["deliveries"] if x["channel"] == "telegram"] == ["Accountant alfa"]
    # Keyin ulangan odam qo'lda qayta yuborish bilan oladi
    link(db, a, "director", 50)
    assert own.post(f"{R}/{r.id}/deliveries/{D['Director alfa']['id']}/retry").json()["status"] == "queued"
    # HR hodisa xabarini olmaydi, lekin hisobot uchun kod ola oladi
    assert a.client("hr").post(R + "/telegram/link-code").status_code == 201 and a.client("viewer").post(R + "/telegram/link-code").status_code == 403


def test_one_broken_channel_does_not_stop_the_others(a, db, monkeypatch):
    link(db, a, "owner", 1)
    monkeypatch.setattr(pdf, "build", lambda v: 1 / 0)
    r = make(db, a.org)
    st = {x.channel: x.status for x in r.deliveries if x.status != "not_linked"}
    assert st == {"website": "published", "pdf": "failed", "xlsx": "generated", "telegram": "queued"} and r.status == "validated"
    monkeypatch.undo()
    c = a.client()
    x = next(x for x in c.get(f"{R}/{r.id}").json()["deliveries"] if x["channel"] == "pdf")
    assert x["can_retry"] and c.post(f"{R}/{r.id}/deliveries/{x['id']}/retry").json()["status"] == "generated"


# ---------- kanallar mosligi ----------
def test_all_channels_show_the_same_snapshot(d, db):
    for r in db.scalars(select(m.Report).where(m.Report.org_id == d.org.id)).all():
        if r.kind == "daily" and r.number < 6:
            continue
        api = d.get(f"{R}/{r.id}").json()["report"]
        p, t = pdf_text(d.get(f"{R}/{r.id}/pdf").content), d.get(f"{R}/{r.id}/telegram").json()["text"]
        wb = load_workbook(io.BytesIO(d.get(f"{R}/{r.id}/xlsx").content))
        rows = {row[0]: row for row in wb["Xulosa"].iter_rows(values_only=True) if row[0]}
        M = {x["key"]: x for x in api["metrics"]}
        for k, x in M.items():
            assert x["text"] == show(k, value(r, k))
            if x["unit"] != "text":
                assert Decimal(str(rows[x["label"]][1])) == Decimal(str(value(r, k))), k
            if x["change"]:
                assert Decimal(str(rows[x["label"]][2])) == Decimal(str(r.data["scopes"]["all"]["metrics"][k]["previous"]))
            if x["kpi"]:
                assert squash(x["text"]) in squash(p), (k, x["text"])
        for k in ("incidents", "critical", "present", "revenue", "expenses", "net"):
            assert squash(M[k]["text"]) in squash(t)
        for s in [*api["summary"], *api["observations"], *api["recommendations"]]:
            assert squash(s["text"]) in squash(p) or squash(s["text"]) in squash(" ".join(map(str, rows)))
        # Varaqdagi yozuvlar yig'indisi ham xuddi shu raqam
        s = lambda sh: sum(Decimal(str(x[5])) for x in wb[sh].iter_rows(min_row=5, values_only=True) if x[1] is not None)  # noqa: E731
        assert s("Daromad") == Decimal(value(r, "revenue")) and s("Xarajat") == Decimal(value(r, "expenses"))
        assert sum(x[3] for x in wb["Davomat"].iter_rows(min_row=5, values_only=True) if x[1]) == value(r, "present")
        assert sum(isinstance(x[0], int) for x in wb["Hodisalar"].iter_rows(min_row=5, values_only=True)) == value(r, "incidents")


def test_xlsx_is_a_proper_workbook_and_safe(a, db):
    db.execute(update(m.Camera).where(m.Camera.id == a.cam.id).values(name="=HYPERLINK(\"http://yomon\")"))
    db.commit()
    db.expire_all()
    ev(db, a, at(23))
    r = make(db, a.org)
    wb = load_workbook(io.BytesIO(xlsx.build(view(r, FULL))))
    ws = wb["Hodisalar"]
    cell = next(c for row in ws.iter_rows(min_row=5) for c in row if isinstance(c.value, str) and "HYPERLINK" in c.value)
    assert cell.data_type == "s" and ws.auto_filter.ref and ws.freeze_panes == "A5" and ws["B5"].is_date and ws["B5"].value == at(23).replace(tzinfo=None)
    assert any(str(c.value).startswith("=COUNT") for row in wb["Xulosa"].iter_rows() for c in row)


def test_reports_carry_no_secrets_or_biometrics(d, db):
    db.add(m.ApiKey(org_id=d.org.id, name="k", scope="bot", prefix="maxfiypr", key_hash="maxfiyhash" * 6))
    db.commit()
    r = db.scalars(select(m.Report).where(m.Report.org_id == d.org.id, m.Report.kind == "weekly").limit(1)).one()
    blob = json.dumps([r.data, r.narrative]).lower()
    assert not any(w in blob for w in ("password", "token", "rtsp", "template", "liveness", "embedding", "maxfiy", "@demo.uz", "phone"))


# ---------- agent nimaga yozadi ----------
def test_agent_never_touches_business_records(d, db):
    own = {"reports", "report_deliveries", "report_schedules", "notifications", "alerts", "audit_logs", "organizations", "alert_reads", "user_sessions", "login_attempts"}
    names = [t.name for t in Base.metadata.sorted_tables if t.name not in own]

    def snap():
        with engine.connect() as c:
            return {t: c.execute(text(f"SELECT md5(coalesce(string_agg(x::text, '' ORDER BY x::text), '')) FROM {t} x")).scalar() for t in names}
    before = snap()
    for k in ("daily", "weekly", "monthly"):
        d.post(R, json={"kind": k, "notify": True})
    for k in ("financial", "warehouse", "workforce"):
        d.post(R, json={"kind": k, "date_from": str(today() - timedelta(days=20)), "date_to": str(today())})
    assert jobs.run_due() == 6 and snap() == before and len(names) > 25


# ---------- demo ----------
def test_demo_is_labelled_simulated_and_triggerable(d, db):
    items = d.get(R, params={"page_size": 100}).json()["items"]
    assert {x["kind"] for x in items} == {"daily", "weekly", "monthly"} and all(x["is_demo"] and x["channels"]["telegram"] == {"simulated": 1} for x in items)
    r = d.post(R, json={"kind": "daily", "notify": True}).json()
    assert d.post(R, json={"kind": "daily", "notify": True}).json()["id"] == r["id"]          # ikki marta bosildi
    assert jobs.run_due() == 1
    x = d.get(f"{R}/{r['id']}").json()
    v = x["report"]
    assert x["trigger"] == "demo" and v["is_demo"] and v["engine"]["kind"] == "rules" and v["engine"]["text"].startswith("DEMO") and "ulanmagan" in v["engine"]["text"]
    assert d.get(f"{R}/{r['id']}/telegram").json()["text"].startswith("DEMO") and "DEMO HISOBOT" in pdf_text(d.get(f"{R}/{r['id']}/pdf").content)
    wb = load_workbook(io.BytesIO(d.get(f"{R}/{r['id']}/xlsx").content))
    assert all("DEMO" in " ".join(str(c.value) for row in ws.iter_rows(max_row=3) for c in row) for ws in wb)
    # Kritik signal: birinchisi yangi hisobot, ikkinchisi takror deb qo'shiladi
    c1 = d.post(R + "/demo/critical", json={"scenario": "camera"}).json()
    c2 = d.post(R + "/demo/critical", json={"scenario": "camera"}).json()
    assert not c1["suppressed"] and c2["suppressed"] and c2["id"] == c1["id"]
    for s in ("fall", "mismatch"):
        assert not d.post(R + "/demo/critical", json={"scenario": s}).json()["suppressed"]
    jobs.run_due()
    x = d.get(f"{R}/{c1['id']}").json()
    assert x["status"] == "validated" and x["suppressed"] == 1 and x["report"]["event"]["simulated"]
    N = m.Notification
    assert db.scalar(select(func.count()).select_from(N).where(N.org_id == d.org.id, N.status != "simulated")) == 0 and "delivered" not in json.dumps(d.get(R).json())
    assert d.post(V + "/demo/reset").status_code == 200 and d.get(R).json()["total"] == 7


def test_real_and_demo_data_never_mix(a, d, db):
    r = make(db, a.org)
    assert not r.is_demo and "DEMO" not in telegram(view(r, FULL)) and "DEMO" not in pdf_text(pdf.build(view(r, FULL))) and value(r, "people") == 0
    assert a.client().post(R, json={"kind": "financial", "date_from": str(today()), "date_to": str(today())}).json()["error"]["code"] == "finance_not_connected"


# ---------- matn tekshiruvi ----------
M0 = {"zone": {"value": 7, "previous": 4, "comparable": True}, "late": {"value": 1, "previous": 5, "comparable": True}, "exposure": {"value": "720000", "previous": None, "comparable": False}, "incidents": {"value": 9, "previous": None, "comparable": False}}


@pytest.mark.parametrize("t", ["Zona {zone.prev} tadan {zone} taga ko‘paydi ({zone.pct}).", "Kechikish {late.diff} taga kamaydi, bu yaxshi belgi.", "Ehtimoliy xavf {exposure}, bu xarajat emas."])
def test_validator_accepts_grounded_text(t):
    assert "{" not in narrate.check(t, M0)


@pytest.mark.parametrize("t,why", [
    ("Zona 7 marta buzildi, ehtiyot bo‘ling.", "raqam"), ("Zona yetti marta buzildi, ehtiyot bo‘ling.", "son"), ("Zona ikki baravar oshdi: {zone}.", "son"), ("Daromad {revenue} bo‘ldi.", "noma'lum"), ("Hodisalar {incidents.prev} edi.", "taqqoslab"),
    ("Zona buzilishi {zone} taga kamaydi.", "yo'nalishi"), ("Kechikishlar {late} taga ko‘paydi.", "yo'nalishi"), ("{zone} ta holat o‘g‘irlikdan dalolat beradi.", "o'g'irlik"), ("{zone} ta holat o'g'irlik belgisi.", "o'g'irlik"), ("Aybdor xodim {zone} marta qayd etilgan.", "ayblov"),
    ("Tizim aniqligi yuqori, {zone} ta holat topildi.", "aniqlik"), ("Kechikkanlarga jarima soling: {late} ta.", "xodimga"), ("Xarajat {exposure} bo‘ldi.", "xavf"), ("Batafsil: https://yomon.uz {zone}", "havola"), ("{zone", "uzunligi"), ("Zona {ZONE} marta buzildi.", "belgi")])
def test_validator_rejects_invented_or_accusing_text(t, why):
    with pytest.raises(narrate.Bad, match=re.escape(why)):
        narrate.check(t, M0)


def test_every_rule_sentence_passes_the_same_number_gate(d, db):
    r = db.scalars(select(m.Report).where(m.Report.org_id == d.org.id, m.Report.kind == "weekly").limit(1)).one()
    data = json.loads(json.dumps(r.data))
    story = json.loads(json.dumps(r.narrative))
    story["all"][0]["summary"][0]["text"] = "Hafta davomida 4321 ta hodisa bo‘ldi."
    with pytest.raises(collect.SourceMismatch, match="4321"):
        jobs.check_numbers(data, story)
    for o in [o for s in r.narrative["all"] for o in s["observations"]]:       # 16.7: har kuzatuvda dalil
        e = o["evidence"]
        assert e["current"] and e["period"] and (e["previous"] is None) == (e["diff"] is None) and e["metric"] in METRICS


# ---------- AI adapteri (soxta server: haqiqiy AI xizmati emas) ----------
class FakeAI:
    def __init__(self):
        self.seen, self.answers, self.status, self.stop = [], [], 200, "end_turn"
        me = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                body = json.loads(self.rfile.read(int(self.headers["content-length"])))
                me.seen.append({"path": self.path, "key": self.headers.get("x-api-key") or self.headers.get("authorization", "").removeprefix("Bearer "), "body": body})
                data = json.loads(body["messages"][0]["content"].split("\n\nAn earlier")[0])
                a = me.answers.pop(0) if len(me.answers) > 1 else me.answers[0]
                out = json.dumps({"type": "error", "error": {"type": "x", "message": "x"}} if me.status != 200 else {"id": "msg_1", "type": "message", "role": "assistant", "model": body["model"], "stop_reason": me.stop, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1},
                                                                                                                     "content": [{"type": "text", "text": json.dumps(a(data) if callable(a) else a)}]}).encode()
                self.send_response(me.status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            def log_message(self, *a):
                pass
        self.srv = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()


@pytest.fixture
def model(monkeypatch):
    f, s = FakeAI(), get_settings()
    for k, v in (("ai_provider", "anthropic"), ("ai_api_key", "sinov-kaliti"), ("ai_base_url", f"http://127.0.0.1:{f.srv.server_port}"), ("ai_timeout_seconds", 5)):
        monkeypatch.setattr(s, k, v)
    yield f
    f.srv.shutdown()


def good(data: dict) -> dict:
    k = next(iter(data["metrics"]))
    return {"summary": [{"text": f"Asosiy ko‘rsatkich hozir {{{k}}} darajasida turibdi."}], "observations": [{"metric": k, "severity": "info", "text": f"Bu ko‘rsatkichni kuzatib boring: {{{k}}}."}], "recommendations": [{"because": k, "text": "Sababini joyida tekshirib ko‘ring."}]}


def allow(db, org):
    o = db.get(m.Organization, org.id)
    o.settings = {**org_settings(o).model_dump(mode="json"), "ai_external": True}
    db.commit()


def test_ai_text_is_used_only_after_validation(d, db, model):
    model.answers = [good]
    r0 = make(db, d.org)
    assert not model.seen and r0.narrative["all"][0]["engine"] == "rules"             # tashkilot rozilik bermagan: hech narsa yuborilmaydi
    allow(db, d.org)
    r = make(db, d.org)
    v = view(r, FULL)
    assert v["engine"]["kind"] == "ai" and v["engine"]["model"] == get_settings().ai_model and v["engine"]["text"].startswith("DEMO")
    assert not any("{" in s["text"] for s in v["summary"]) and v["observations"][0]["evidence"]["current"] and len(model.seen) == 4
    # Modelga ketgani: faqat bitta guruh ko'rsatkichlari. Ism, matnli tavsif, boshqa guruh yo'q
    names = [e.full_name for e in db.scalars(select(m.Employee).where(m.Employee.org_id == d.org.id))]
    for x in model.seen:
        p = json.loads(x["body"]["messages"][0]["content"])
        assert len({METRICS[k].group for k in p["metrics"]}) == 1 and not any(n in json.dumps(x["body"], ensure_ascii=False) for n in names)
        assert set(p) == {"section", "report", "period", "compared_with", "metrics", "gaps"} and "tools" not in x["body"] and x["key"] == "sinov-kaliti"
    assert "sinov-kaliti" not in json.dumps(d.get(R + "/settings").json())
    for a in ("manager", "hr"):          # AI yozgan matn ham guruh bo'yicha ajratilgan
        assert {s["group"] for s in view(r, audience(a, [], None))["summary"]} <= {"ops", "docs", "workforce"}


def test_ai_writes_for_each_reader_language_and_each_is_checked(d, db, model):
    """Oluvchi rus tilini tanlagan: model shu tilda ham yozadi. Bir tilda taqiqlangan gap chiqsa, faqat o'sha tilda qoida matni turadi."""
    def answer(data, lang):
        k = next(iter(data["metrics"]))
        t = {"uz": "Asosiy ko‘rsatkich hozir {%s} darajasida turibdi.", "ru": "Главный показатель сейчас на уровне {%s}."}[lang] % k
        return {"summary": [{"text": t if not (lang == "ru" and data["section"] == "Ombor hujjatlari") else "Товар украли со склада, это видно."}], "observations": [], "recommendations": []}
    real = ai._ask
    seen = []

    def ask(messages, lang="uz"):
        data = json.loads(messages[0]["content"].split("\n\nAn earlier")[0])
        seen.append(lang)
        return ai.Section.model_validate(answer(data, lang)), "sinov-model"
    ai._ask = ask
    try:
        d.user.language = "ru"
        db.merge(d.user)
        db.commit()
        allow(db, d.org)
        r = make(db, d.org)
    finally:
        ai._ask = real
    assert set(seen) == {"uz", "ru"} and jobs.languages(db, d.org) == ("uz", "ru")      # ingliz tilini hech kim tanlamagan: so'ralmaydi
    ru, uz = view(r, FULL, "ru"), view(r, FULL, "uz")
    text = {s["group"]: s["text"] for s in ru["summary"]}
    assert text["ops"].startswith("Главный показатель") and "украл" not in json.dumps(ru, ensure_ascii=False)
    assert "документ" in text["docs"].lower() and uz["summary"][0]["text"].startswith("Asosiy ko‘rsatkich")
    en = view(r, FULL, "en")                                 # AI yozmagan til: o'sha nusxadagi raqamlardan qoida matni, inglizcha
    assert en["metrics"][0]["label"] == "New events" and en["engine"]["kind"] == "rules" and "daraja" not in json.dumps(en["summary"]) and en["summary"][0]["text"].startswith("During")


@pytest.mark.parametrize("bad", [
    lambda d: good(d) | {"summary": [{"text": "Kun davomida 4321 ta hodisa bo‘ldi, bu juda ko‘p."}]}, lambda d: good(d) | {"observations": [{"metric": "yoq", "severity": "info", "text": "Umumiy holat yaxshi ko‘rinadi."}]},
    lambda d: good(d) | {"recommendations": [{"because": next(iter(d["metrics"])), "text": "O‘g‘irlik bo‘lgan, aybdorni ishdan bo‘shating."}]}, lambda d: {"summary": [], "observations": [], "recommendations": []}])
def test_ai_that_invents_or_accuses_is_replaced_by_rules(d, db, model, bad):
    allow(db, d.org)
    model.answers = [bad]
    r = make(db, d.org)
    s = r.narrative["all"]
    assert all(x["engine"] == "rules" and "tekshiruvdan" in x["note"] for x in s) and len(model.seen) == 8        # har guruhga ikki urinish
    assert "4321" not in json.dumps(r.narrative) and "bo‘shat" not in json.dumps(r.narrative, ensure_ascii=False)
    assert "AI modeli javob bermadi" in view(r, FULL)["engine"]["text"]
    assert "rejected by the validator" in model.seen[-1]["body"]["messages"][0]["content"] or "rejected by the validator" in model.seen[-2]["body"]["messages"][0]["content"]


@pytest.mark.parametrize("status,stop,why", [(401, "end_turn", "kaliti"), (400, "end_turn", "400"), (200, "refusal", "to‘liq emas"), (200, "max_tokens", "")])
def test_ai_outage_never_blocks_the_report(a, db, model, status, stop, why):
    allow(db, a.org)
    model.answers, model.status, model.stop = [good], status, stop
    r = make(db, a.org)
    assert r.status == "validated" and all(x["engine"] == "rules" and why in x["note"] for x in r.narrative["all"])


def test_ai_is_off_without_a_key():
    assert not ai.configured() and get_settings().ai_provider == ""

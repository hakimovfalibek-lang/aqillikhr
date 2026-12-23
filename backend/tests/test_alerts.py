"""Telegram ogohlantirishlari: pauza, tinch soatlar, shaxsiy tanlov, tugmalar, klip va Excel navbati."""
from datetime import datetime, time, timedelta
from pathlib import Path

import pytest
from conftest import at, jpeg, send
from sqlalchemy import select

from app import models as m
from app.services import notifications as nt
from app.services import video
from app.services.demo_media import ROOT as MEDIA
from app.timeutil import TASHKENT, now


@pytest.fixture
def tg(a):
    """Menejer Telegrami; tashkilotda standart 60 soniyalik pauza."""
    a.org.settings = {**a.org.settings, "alert_pause_seconds": 60}
    r = m.TelegramRecipient(org_id=a.org.id, chat_id=1, user_id=a.users["manager"].id, display_name="Menejer", source="link", min_severity="info")
    a.db.add(r)
    a.db.commit()
    a.r = r
    return a


def lease(anon, key, media=True):
    return anon.post("/api/v1/bot/notifications/lease", json={"limit": 50, "media": media}, headers=key).json()["items"]


def done(anon, key, x, mid=10):
    return anon.post(f"/api/v1/bot/notifications/{x['id']}/result", json={"ok": True, "message_id": mid}, headers=key).json()["status"]


def ev(anon, key, t, **kw):
    r = send(anon, key, vaqt=t.isoformat(), **kw)
    assert r.status_code < 300, r.text
    return r.json()


def test_pause_is_per_camera_and_kind_and_never_loses_the_event(tg, anon):
    a, key, bot, t = tg, tg.key("ingest"), tg.key("bot"), at(23, 10)
    a.db.add(m.Camera(org_id=a.org.id, code="CAM-02", name="Hovli", warehouse_id=a.wh.id))
    a.db.commit()
    first = ev(anon, key, t)
    assert first["navbatga"] == 1
    x, = lease(anon, bot)
    assert done(anon, bot, x) == "delivered"
    # Bir daqiqa ichidagi ikkita takror: hodisa bor, xabar yo'q, oldingi xabarda soni oshadi
    held = [ev(anon, key, t + timedelta(seconds=s)) for s in (20, 59)]
    assert [h["navbatga"] for h in held] == [0, 0] and a.db.scalar(select(m.func.count()).select_from(m.Event)) == 3
    u, = lease(anon, bot)
    assert u["kind"] == "update" and u["message_id"] == 10 and "Takror: +2" in u["text"]
    done(anon, bot, u)
    c = a.client("manager")
    assert "alert_held" in [h["action"] for h in c.get(f"/api/v1/events/{held[0]['id']}").json()["history"]]
    # Boshqa kamera, boshqa tur va pauza tugagandan keyingi signal alohida xabar bo'ladi
    assert ev(anon, key, t + timedelta(seconds=30), kamera="CAM-02")["navbatga"] == 1
    assert ev(anon, key, t + timedelta(seconds=30), matn="Yengil avtomobil aniqlandi", turi="vehicle_detected")["navbatga"] == 1
    assert ev(anon, key, t + timedelta(seconds=125))["navbatga"] == 1
    # Pauza sozlanadi: 0 = o'chiq
    o = a.client("owner")
    org = o.get("/api/v1/organization").json()
    assert o.put("/api/v1/organization", json={"name": org["name"], "settings": {"alert_pause_seconds": 0}}).status_code == 200
    assert ev(anon, key, t + timedelta(seconds=126))["navbatga"] == 1


def test_more_severe_signal_does_not_wait_for_the_pause(tg, anon):
    a, key = tg, tg.key("ingest")
    a.wh.work_end = time(23, 0)
    a.db.commit()
    assert ev(anon, key, at(22, 59, 1) + timedelta(seconds=40))["navbatga"] == 1       # ish vaqtida: oddiy
    r = ev(anon, key, at(23, 0, 1) + timedelta(seconds=10))                            # ish vaqtidan keyin: kritik
    assert r["navbatga"] == 1
    assert a.db.get(m.Event, r["id"]).severity == "critical"


def test_quiet_hours_delay_but_never_drop(tg, anon):
    a, r = tg, tg.r
    day = datetime(2026, 12, 22, tzinfo=TASHKENT)
    r.quiet_start, r.quiet_end = time(22), time(7)
    f = lambda h, mi=0, sev="warning": nt.quiet_until(r, sev, day.replace(hour=h, minute=mi))  # noqa: E731
    assert f(23) == day.replace(hour=7) + timedelta(days=1) and f(3) == day.replace(hour=7) and f(7) is None and f(21, 59) is None and f(23, sev="critical") is None
    r.quiet_critical = False
    assert f(23, sev="critical") is not None
    r.quiet_start, r.quiet_end = time(12), time(13)
    assert f(12, 30) == day.replace(hour=13) and f(13) is None and f(23) is None
    # Butun yo'l: hozir tinch soat, xabar navbatda kutadi, keyin yetkaziladi
    lt = now().astimezone(TASHKENT)
    r.quiet_start, r.quiet_end = (lt - timedelta(minutes=5)).time(), (lt + timedelta(minutes=30)).time()
    a.db.commit()
    key, bot = a.key("ingest"), a.key("bot")
    assert ev(anon, key, at(23, 10))["navbatga"] == 1 and lease(anon, bot) == []
    n = a.db.scalars(select(m.Notification)).one()
    assert n.status == "queued" and timedelta(minutes=25) < n.next_attempt_at - now() <= timedelta(minutes=30)
    n.next_attempt_at = now()
    a.db.commit()
    assert len(lease(anon, bot)) == 1


def test_each_manager_picks_cameras_kinds_and_only_their_own(tg, anon, b):
    a, r = tg, tg.r
    man, own, hr = a.client("manager"), a.client("owner"), a.client("hr")
    url = f"/api/v1/integrations/telegram/recipients/{r.id}"
    assert man.patch(url, json={"camera_ids": [str(a.cam.id)], "categories": ["zone_breach", "camera_error"], "quiet_start": "22:00", "quiet_end": "07:00", "reports": False}).status_code == 200
    v = next(x for x in own.get("/api/v1/integrations").json()["telegram"]["recipients"])
    assert v["camera_ids"] == [str(a.cam.id)] and v["categories"] == ["zone_breach", "camera_error"] and v["quiet_start"] == "22:00:00" and v["reports"] is False and v["min_severity"] == "info"
    assert ev(anon, a.key("ingest"), at(23, 10))["navbatga"] == 0              # odam signali tanlanmagan
    man.patch(url, json={"categories": None, "quiet_start": None, "quiet_end": None})
    assert ev(anon, a.key("ingest"), at(23, 15))["navbatga"] == 1
    man.patch(url, json={"camera_ids": []})
    assert ev(anon, a.key("ingest"), at(23, 20))["navbatga"] == 0              # birorta kamera tanlanmagan
    # Ruxsat va noto'g'ri qiymatlar
    assert man.patch(url, json={"is_blocked": True}).status_code == 403
    assert hr.patch(url, json={"reports": True}).status_code == 403
    assert b.client("owner").patch(url, json={"reports": True}).status_code == 404
    for bad in ({"quiet_start": "22:00"}, {"quiet_start": "07:00", "quiet_end": "07:00"}, {"camera_ids": [str(b.cam.id)]}, {"categories": ["hammasi"]}):
        assert man.patch(url, json=bad).status_code == 422, bad
    r2 = m.TelegramRecipient(org_id=a.org.id, chat_id=2, user_id=a.users["owner"].id, display_name="Ega", source="link")
    a.db.add(r2)
    a.db.commit()
    assert man.patch(f"/api/v1/integrations/telegram/recipients/{r2.id}", json={"reports": False}).status_code == 403
    assert man.post("/api/v1/integrations/telegram/test").json()["queued"] == 1 and own.post("/api/v1/integrations/telegram/test").json()["queued"] == 2
    assert own.post("/api/v1/integrations/telegram/test", json={"recipient_id": str(r.id)}).json()["queued"] == 1


def test_buttons_acknowledge_confirm_and_false_alarm(tg, anon):
    a, bot, key = tg, tg.key("bot"), tg.key("ingest")
    act = lambda e, what, seen: anon.post("/api/v1/bot/action", json={"chat_id": 1, "event_id": e, "action": what, "seen_status": seen}, headers=bot)  # noqa: E731
    e = ev(anon, key, at(23, 10))["id"]
    r = act(e, "seen", "new").json()
    assert r["status"] == "under_review" and r["can_recheck"] is False
    x = a.db.get(m.Event, e)
    a.db.refresh(x)
    assert x.assigned_to == a.users["manager"].id
    assert act(e, "seen", "new").status_code == 409                             # eski tugma ikkinchi marta ishlamaydi
    assert act(e, "confirm", "under_review").json()["status"] == "confirmed"
    a.db.refresh(x)
    assert x.confirmed_kind == "security_breach" and act(e, "false_alarm", "under_review").status_code == 409
    g = ev(anon, key, at(14, 0), matn="Tovar chiqdi", turi="goods_movement", yonalish="outgoing", miqdor=5, mahsulot_kodi="Q-1")["id"]
    act(g, "seen", "new")
    act(g, "confirm", "under_review")
    assert a.db.get(m.Event, g).confirmed_kind == "inventory_discrepancy"
    f = ev(anon, key, at(23, 50))["id"]
    assert act(f, "false_alarm", "new").json()["status"] == "false_positive"
    log = list(a.db.scalars(select(m.AuditLog).where(m.AuditLog.action == "event.status")))
    assert len(log) == 5 and {x.channel for x in log} == {"telegram"} and {x.user_id for x in log} == {a.users["manager"].id}


def test_clip_follows_the_delivered_alert_only(tg, anon):
    a, bot, key = tg, tg.key("bot"), tg.key("ingest")
    e = ev(anon, key, at(23, 10), img=jpeg())["id"]
    mp4 = bytes.fromhex("0000001866747970") + b"mp42" + b"\0" * 64
    up = lambda i, data: anon.post(f"/api/v1/ingest/events/{i}/video", files={"video": ("k", data, "video/mp4")}, headers=key)  # noqa: E731
    assert up(e, mp4).status_code == 201
    x, = lease(anon, bot)                                   # avval ogohlantirish, klip kutadi
    assert x["kind"] == "event" and x["has_image"]
    done(anon, bot, x, 55)
    a.db.execute(m.Notification.__table__.update().where(m.Notification.kind == "clip").values(next_attempt_at=now()))
    a.db.commit()
    assert lease(anon, bot, media=False) == []              # eski bot klipni ololmaydi: unga berilmaydi
    c, = lease(anon, bot)
    assert c["kind"] == "clip" and c["reply_to"] == 55
    assert anon.get(f"/api/v1/bot/events/{e}/video", headers=bot).content == mp4
    done(anon, bot, c, 56)
    assert lease(anon, bot) == []
    # Pauza sababli xabari yuborilmagan hodisaning klipi ham yuborilmaydi
    e2 = ev(anon, key, at(23, 10) + timedelta(seconds=5))["id"]
    up(e2, mp4 + b"2")
    assert [n["kind"] for n in lease(anon, bot)] == ["update"]


@pytest.mark.skipif(not video.ffmpeg(), reason="ffmpeg yo'q")
def test_webm_clip_is_converted_for_telegram(tg, anon):
    e = ev(anon, tg.key("ingest"), at(23, 10))["id"]
    src = min(Path(MEDIA).glob("*/video.webm"), key=lambda p: p.stat().st_size)
    key, bot = tg.key("ingest"), tg.key("bot")
    assert anon.post(f"/api/v1/ingest/events/{e}/video", files={"video": ("k.webm", src.read_bytes(), "video/webm")}, headers=key).status_code == 201
    r = anon.get(f"/api/v1/bot/events/{e}/video", headers=bot)
    assert r.headers["content-type"] == "video/mp4" and r.content[4:8] == b"ftyp" and len(r.content) > 10_000


def test_parallel_signals_send_one_message(tg, anon):
    """Bir lahzada kelgan 8 ta signal: sakkiztasi ham yoziladi, xabar bitta."""
    from concurrent.futures import ThreadPoolExecutor
    key, t = tg.key("ingest"), at(23, 10)
    with ThreadPoolExecutor(8) as ex:
        got = list(ex.map(lambda i: ev(anon, key, t + timedelta(seconds=i)), range(8)))
    assert sorted(g["navbatga"] for g in got) == [0] * 7 + [1] and len({g["id"] for g in got}) == 8
    n = tg.db.scalars(select(m.Notification).where(m.Notification.kind == "event")).one()
    assert n.repeats == 7

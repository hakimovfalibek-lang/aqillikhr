"""Moliyaviy tahlil (demo modul): formula, hayot sikli, ish haqi, hodisa → xavf → taklif → tasdiq, ruxsat va ajratish."""
import io
import threading
import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from openpyxl import load_workbook
from sqlalchemy import func, select

from app import models as m
from app.db import SessionLocal
from app.services import demo, finance
from app.timeutil import now, today

from conftest import World

V = "/api/v1"
F = V + "/finance"


@pytest.fixture
def w(db):
    """Bo'sh demo tashkilot: barcha rollar, bitta ombor va bitta sex."""
    x = World(db, "demo", is_demo=True)
    finance.sync_unit(db, x.wh)
    shop = m.FinanceUnit(org_id=x.org.id, kind="workshop", name="Qadoqlash sexi")
    db.add(shop)
    db.commit()
    x.shop, x.store = shop.id, db.scalar(select(m.FinanceUnit.id).where(m.FinanceUnit.warehouse_id == x.wh.id))
    return x


def add(c, tur="income", amount="1000000", unit=None, category=None, action="draft", **k):
    kind = tur
    return c.post(F + "/entries", json={"kind": kind, "category": category or ("service" if kind == "income" else "utilities"), "unit_id": str(unit) if unit else None, "amount": amount, "entry_date": str(today()), "description": "Sinov yozuvi", "action": action, **k})


def act(c, e, action, note=None, **k):
    return c.post(f"{F}/entries/{e['id']}/action", json={"action": action, "note": note, **k})


def net(c, **p):
    return {k: Decimal(v) for k, v in c.get(F + "/overview", params=p).json()["totals"].items()}


def decide(c, eid, status, note, kind=None):
    v = c.get(f"{V}/events/{eid}").json()["version"]
    r = c.post(f"{V}/events/{eid}/status", json={"status": status, "note": note, "confirmed_kind": kind, "version": v})
    assert r.status_code == 200, r.text


def goods(w, qty=11, doc_qty=8, value="62000", confirm=True, code="Q-22"):
    """Hujjati bor tovar hodisasi (miqdor farqli) va uni menejer tasdig'i."""
    from app.services import events
    db, at = w.db, now() - timedelta(minutes=20)
    if doc_qty:
        db.add(m.InventoryDocument(org_id=w.org.id, warehouse_id=w.wh.id, doc_type="outgoing", number=f"D-{uuid.uuid4().hex[:5]}", doc_date=at, status="posted", source="demo", lines=[
            m.DocumentLine(org_id=w.org.id, line_no=1, product_code=code, product_name="Quti", quantity=doc_qty, unit_value=Decimal(value) if value else None)]))
        db.flush()
    ev, _, _ = events.ingest(db, w.org, camera_ref="CAM-01", text="Quti chiqdi", occurred_at=at, key=f"t:{uuid.uuid4()}", source="demo", category="goods_movement", direction="outgoing", object_count=Decimal(qty), product_code=code)
    db.commit()
    if confirm:
        decide(w.client("manager"), ev.id, "confirmed", "Uch quti ortiq", "inventory_discrepancy")
    return ev.id


# ---------- formula va hayot sikli ----------
def test_only_approved_counts_and_units_reconcile(w):
    c = w.client("accountant")
    add(c, "income", "500000.50", w.shop, action="approve")
    add(c, "income", "300000", w.store, action="approve")
    add(c, "expense", "120000.25", w.shop, action="approve")
    add(c, "expense", "80000", None, action="approve", category="other_expense")
    for a in ("draft", "submit"):                                       # qoralama va kutayotgan yozuv hisobga kirmaydi
        add(c, "income", "9999999", w.shop, action=a), add(c, "expense", "7777777", w.shop, action=a)
    o = c.get(F + "/overview").json()
    t = {k: Decimal(v) for k, v in o["totals"].items()}
    assert t["revenue"] == Decimal("800000.50") and t["expenses"] == Decimal("200000.25") and t["net"] == Decimal("600000.25")
    units = sum(Decimal(u["net"]) for u in o["units"]) + Decimal(o["unallocated"]["net"])
    assert units == t["net"] == Decimal(o["consolidated"]["net"]) and Decimal(o["unallocated"]["expenses"]) == 80000
    assert net(c, unit=str(w.shop))["net"] == Decimal("380000.25") and net(c, unit=str(w.store))["net"] == 300000
    assert net(c, unit="workshop") == net(c, unit=str(w.shop)) and net(c, unit="none")["net"] == -80000
    assert sum(Decimal(x["amount"]) for x in o["categories"]["expense"]) == t["expenses"] and sum(Decimal(x["net"]) for x in o["months"]) == t["net"]
    assert o["pending"]["income"] == {"count": 1, "amount": "9999999.00"}


def test_period_filters_and_comparison(w):
    c = w.client("owner")
    first = today().replace(day=1)
    last = first - timedelta(days=1)
    add(c, "income", "100", w.shop, action="approve", entry_date=str(first)), add(c, "income", "40", w.shop, action="approve", entry_date=str(last))
    assert net(c, date_from=str(first), date_to=str(today()))["revenue"] == 100 and net(c, date_from=str(last), date_to=str(last))["revenue"] == 40
    assert finance.previous(date(2026, 4, 1), date(2026, 6, 30)) == (date(2026, 1, 1), date(2026, 3, 31))   # chorak
    assert finance.previous(date(2026, 1, 1), date(2026, 12, 31)) == (date(2025, 1, 1), date(2025, 12, 31))   # yil
    assert finance.previous(date(2026, 3, 1), date(2026, 3, 31)) == (date(2026, 2, 1), date(2026, 2, 28))
    assert finance.previous(date(2026, 3, 1), date(2026, 3, 30)) == (date(2026, 2, 1), date(2026, 2, 28)) and finance.previous(date(2026, 5, 10), date(2026, 5, 19)) == (date(2026, 4, 30), date(2026, 5, 9))
    p = c.get(F + "/profitability", params={"date_from": str(first), "date_to": str(today()), "compare": "year"}).json()
    assert p["previous_from"] == str(first.replace(year=first.year - 1)) and p["comparable"] is False
    assert c.get(F + "/overview", params={"date_from": "2026-05-02", "date_to": "2026-05-01"}).status_code == 422 and c.get(F + "/overview", params={"unit": "xato"}).status_code == 422


def test_lifecycle_draft_edit_reject_reverse_and_history(w):
    c = w.client("accountant")
    e = add(c, "expense", "100000", w.shop).json()
    assert e["status"] == "draft" and e["editable"] and e["code"].startswith("F-") and act(c, e, "approve").status_code == 409       # qoralama to'g'ridan tasdiqlanmaydi
    body = {"kind": "expense", "category": "logistics", "unit_id": str(w.store), "amount": "250000.75", "entry_date": str(today()), "description": "Tuzatilgan yozuv"}
    e = c.put(f"{F}/entries/{e['id']}", json=body).json()
    assert e["amount"] == "250000.75" and [u["id"] for u in e["units"]] == [str(w.store)] and e["units"][0]["amount"] == "250000.75"
    e = act(c, e, "submit").json()
    assert c.put(f"{F}/entries/{e['id']}", json=body).status_code == 409 and c.delete(f"{F}/entries/{e['id']}").status_code == 409
    assert act(c, e, "approve", version=1).json()["error"]["code"] == "stale"
    e = act(c, e, "approve", version=e["version"]).json()
    assert e["status"] == "approved" and net(c)["expenses"] == Decimal("250000.75") and act(c, e, "approve").status_code == 409     # ikki marta hisoblanmaydi
    assert c.delete(f"{F}/entries/{e['id']}").status_code == 409 and act(c, e, "reverse").status_code == 422                       # sababsiz storno yo'q
    e = act(c, e, "reverse", "Hisob ikki marta kiritilgan").json()
    assert e["status"] == "reversed" and net(c)["expenses"] == 0 and [h["action"] for h in e["history"]] == ["create", "update", "submit", "approve", "reverse"] and e["history"][-1]["note"] == "Hisob ikki marta kiritilgan"
    assert c.get(f"{F}/entries/{e['id']}").status_code == 200                                                                      # yozuv yo'qolmaydi
    x = act(c, add(c, "income", "5", w.shop, action="submit").json(), "reject", "Asos yo‘q").json()
    assert x["status"] == "rejected" and net(c)["revenue"] == 0 and act(c, x, "approve").status_code == 409
    d = add(c, "income", "5").json()
    assert c.delete(f"{F}/entries/{d['id']}").status_code == 204 and c.get(f"{F}/entries/{d['id']}").status_code == 404


def test_validation(w):
    c = w.client("accountant")
    for bad in ({"amount": "0"}, {"amount": "-5"}, {"amount": "1.234"}, {"amount": "NaN"}, {"category": "utilities"}, {"category": "payroll"}, {"entry_date": str(today() + timedelta(days=1))}, {"description": " "}, {"kind": "x"}):
        assert add(c, **{"category": "service", **bad}).status_code == 422, bad
    r = add(c, "expense", category="payroll")
    assert r.status_code == 422 and "ikki marta" in r.json()["error"]["message"] and add(c, "expense", category="inventory_loss").status_code == 422
    assert add(c, unit=uuid.uuid4()).status_code == 404


def test_list_filter_search_sort(w):
    c = w.client("accountant")
    for a, cat in (("300", "utilities"), ("100", "logistics"), ("200", "maintenance")):
        add(c, "expense", a, w.shop, category=cat, action="approve", description=f"Yozuv {cat}")
    get = lambda **p: c.get(F + "/entries", params=p).json()  # noqa: E731
    assert [x["amount"] for x in get(sort="amount", order="asc")["items"]] == ["100.00", "200.00", "300.00"]
    assert get(category="logistics")["total"] == 1 and get(q="maint")["total"] == 1 and get(q="F-00002")["items"][0]["amount"] == "100.00" and get(unit="none")["total"] == 0 and get(unit=str(w.shop), status="approved")["amount"] == "600.00"
    assert get(kind="income")["total"] == 0 and get(status="draft")["total"] == 0 and get()["counts"]["approved"]["count"] == 3
    wb = load_workbook(io.BytesIO(c.get(F + "/export/entries.xlsx").content)).active
    assert "DEMO" in wb.cell(1, 1).value and wb.max_row == 5 + 1 + 3
    assert load_workbook(io.BytesIO(c.get(F + "/export/profitability.xlsx").content)).active.max_row >= 9


# ---------- ruxsat va ajratish ----------
def test_roles_and_real_org_isolation(w, a):
    e = add(w.client("accountant"), action="submit").json()
    for role, view, manage in (("owner", 200, 200), ("director", 200, 409), ("accountant", 200, 409), ("manager", 403, 403), ("hr", 403, 403), ("viewer", 403, 403)):
        c = w.client(role)
        assert c.get(F + "/overview").status_code == c.get(F + "/entries").status_code == c.get(F + "/profitability").status_code == c.get(f"{F}/entries/{e['id']}").status_code == view, role
        assert act(c, e, "approve").status_code == manage, role                                        # ega tasdiqladi, keyingilarga 409
        assert ("finance" in c.get(V + "/dashboard").json()) == (view == 200)
    r = a.client("owner")                                                                              # haqiqiy tashkilot: modul yopiq
    assert {r.get(F + p).status_code for p in ("/overview", "/entries", "/profitability", f"/entries/{e['id']}")} == {403} and add(r).status_code == 403 and r.get(F + "/overview").json()["error"]["code"] == "demo_only"
    assert r.get(F + "/units").json() == [] and "finance" not in r.get(V + "/dashboard").json() and r.post(V + "/demo/finance", json={"kind": "income"}).status_code == 403


def test_other_demo_org_cannot_read(w, db):
    other = World(db, "demo2", is_demo=True)
    e, c = add(w.client("owner"), unit=w.shop).json(), other.client("owner")
    assert c.get(f"{F}/entries/{e['id']}").status_code == act(c, e, "submit").status_code == add(c, unit=w.shop).status_code == c.get(F + "/overview", params={"unit": str(w.shop)}).status_code == 404
    assert c.get(F + "/entries").json()["total"] == 0


# ---------- ish haqi ----------
def _payroll(w, unit):
    db, last = w.db, today().replace(day=1) - timedelta(days=1)
    first = last.replace(day=1)
    two = m.Employee(org_id=w.org.id, code="X-2", full_name="Ikkinchi Xodim", warehouse_id=w.wh.id)
    db.get(m.Employee, w.emp.id).finance_unit_id = unit
    db.add(two)
    db.flush()
    db.add(m.EmployeeRate(org_id=w.org.id, employee_id=two.id, effective_from=first, daily_rate=80000))
    for e, mins in ((w.emp.id, 600), (two.id, 480)):
        at = now() - timedelta(days=(today() - first).days)
        db.add(m.AttendanceRecord(org_id=w.org.id, employee_id=e, work_date=first, check_in_at=at, check_out_at=at + timedelta(minutes=mins), regular_minutes=mins, overtime_minutes=0, verification="verified", check_in_method="demo"))
    db.commit()
    c = w.client("accountant")
    return c, c.post(V + "/payroll/periods", json={"name": "Sinov davri", "start_date": str(first), "end_date": str(last)}).json()


def test_payroll_posts_exactly_once_to_right_unit(w, db):
    c, p = _payroll(w, w.shop)
    assert net(c)["payroll"] == 0 and [x["name"] for x in c.get(F + "/overview").json()["draft_payroll"]] == ["Sinov davri"]      # yakunlanmagan davr xarajat emas
    res = []
    cs = [w.client("accountant") for _ in range(4)]
    ts = [threading.Thread(target=lambda c=c: res.append(c.post(f"{V}/payroll/periods/{p['id']}/finalize", json={}).status_code)) for c in cs]
    [t.start() for t in ts], [t.join() for t in ts]
    assert sorted(res) == [200, 409, 409, 409]
    e = c.get(F + "/entries", params={"origin": "payroll"}).json()
    x = e["items"][0]
    assert e["total"] == 1 and x["status"] == "approved" and x["payroll_period_id"] == p["id"] and Decimal(x["amount"]) == Decimal(p["total"]) == 304000 and x["entry_date"] == p["end_date"]
    assert {u["id"]: u["amount"] for u in x["units"]} == {str(w.shop): "224000.00", None: "80000.00"}                              # bo'linmasi noma'lum xodim — taqsimlanmagan
    assert net(c)["payroll"] == 304000 and net(c, unit=str(w.shop))["payroll"] == 224000 and c.get(F + "/overview").json()["draft_payroll"] == []
    assert act(c, x, "reverse", "Sinab ko‘rish").json()["error"]["code"] == "payroll_locked"
    with SessionLocal() as s, pytest.raises(Exception, match="uq_finance_entries_payroll"):                                       # bazaning o'zi ham to'sadi
        finance.post_payroll(s, s.get(m.Organization, w.org.id), s.get(m.PayrollPeriod, uuid.UUID(p["id"])), w.users["owner"].id)


def test_real_org_payroll_creates_no_finance_entry(a, db):
    c, p = _payroll(a, None)
    assert c.post(f"{V}/payroll/periods/{p['id']}/finalize", json={}).status_code == 200 and db.scalar(select(func.count()).select_from(m.FinanceEntry)) == 0


def test_employee_put_without_unit_keeps_it(w, db):
    c = w.client("hr")
    base = {"code": "X-1", "full_name": "Alisher Karimov", "warehouse_id": str(w.wh.id)}
    assert c.put(f"{V}/employees/{w.emp.id}", json={**base, "finance_unit_id": str(w.shop)}).json()["finance_unit_id"] == str(w.shop)
    assert c.put(f"{V}/employees/{w.emp.id}", json=base).json()["finance_unit_id"] == str(w.shop)          # eski mijoz maydonni yubormaydi
    assert c.put(f"{V}/employees/{w.emp.id}", json={**base, "finance_unit_id": None}).json()["finance_unit_id"] is None


# ---------- hodisa → moliyaviy ta'sir ----------
def test_incident_to_expense_full_chain(w):
    mgr, acc = w.client("manager"), w.client("accountant")
    eid = goods(w, confirm=False)
    url = f"{F}/incidents/{eid}"
    i = mgr.get(url).json()
    assert i["suggestion"]["quantity"] == "3.000" and Decimal(i["suggestion"]["amount"]) == 186000 and i["exposure"] is None and net(acc)["net"] == 0     # farq × hujjatdagi qiymat, o'zi hech narsa yozmaydi
    assert mgr.post(url + "/proposal", json={"note": "Zarar taklifi"}).status_code == 409                                         # baho yo'q
    s = i["suggestion"]
    i = mgr.put(url + "/exposure", json={"quantity": s["quantity"], "line_id": s["line_id"], "unit_value": "1"}).json()
    assert i["exposure"]["amount"] == "186000.00" and i["exposure"]["source"] == "document"                                       # qiymat hujjatdan, brauzerdan emas
    o = acc.get(F + "/overview").json()
    assert o["exposures"]["amount"] == "186000.00" and Decimal(o["totals"]["net"]) == 0                                           # A: xavf — xarajat emas
    assert "tasdiqlashi kerak" in i["blocked"] and mgr.post(url + "/proposal", json={"note": "Zarar taklifi"}).status_code == 409  # ko'rib chiqilmagan hodisadan taklif chiqmaydi
    decide(mgr, eid, "confirmed", "Uch quti ortiq", "inventory_discrepancy")
    i = mgr.post(url + "/proposal", json={"note": "Uch quti bo‘yicha zarar"}).json()
    p = i["proposals"][0]
    assert p["status"] == "pending" and net(acc)["losses"] == 0 and acc.get(F + "/overview").json()["exposures"]["count"] == 0      # B: kutayotgan taklif ham kirmaydi
    assert mgr.post(url + "/proposal", json={"note": "Yana bir marta"}).status_code == 409 and mgr.put(url + "/exposure", json={"quantity": 9, "unit_value": 9}).status_code == 409
    assert act(mgr, p, "approve").status_code == 403 and act(w.client("hr"), p, "approve").status_code == 403 and act(w.client("viewer"), p, "approve").status_code == 403
    d = acc.get(f"{F}/entries/{p['id']}").json()
    assert d["basis"]["event"]["number"] and d["basis"]["conclusion"] == "Uch quti ortiq" and d["basis"]["document"] and d["event_id"] == str(eid) and d["can_open_event"] is False
    assert acc.get(f"{V}/events/{eid}").status_code == 403                                                                        # hisobchi kamera hodisasini baribir ochmaydi
    assert act(acc, p, "approve", "Dalolatnoma asosida").json()["status"] == "approved"
    assert net(acc)["losses"] == net(acc)["expenses"] == 186000 and net(acc, unit=str(w.store))["losses"] == 186000 and net(acc, unit=str(w.shop))["losses"] == 0   # C: to'g'ri bo'linmaga
    assert acc.get(V + "/dashboard").json()["finance"]["totals"]["losses"] == "186000.00"
    assert any(x["kind"] == "finance" and x["link"].endswith(str(eid)) for x in mgr.get(V + "/alerts").json()["items"])
    assert act(acc, p, "reverse", "Quti topildi").json()["status"] == "reversed" and net(acc)["losses"] == 0
    assert mgr.get(url).json()["blocked"] is None                                                                                 # stornodan keyin yangi taklif mumkin


def test_rejected_proposal_and_reopened_incident(w):
    mgr, own = w.client("manager"), w.client("director")
    eid = goods(w)
    url = f"{F}/incidents/{eid}"
    line = mgr.get(url).json()["suggestion"]
    mgr.put(url + "/exposure", json={"quantity": 3, "line_id": line["line_id"]})
    p = mgr.post(url + "/proposal", json={"note": "Birinchi taklif"}).json()["proposals"][0]
    assert act(own, p, "reject").status_code == 422
    assert act(own, p, "reject", "Qutilar qaytarilgan").json()["status"] == "rejected" and net(own)["losses"] == 0                  # D: rad etilgan, tarixda qoladi
    p2 = mgr.post(url + "/proposal", json={"note": "Yangi dalil bilan"}).json()["proposals"][0]
    decide(mgr, eid, "under_review", "Qayta ochildi")
    r = act(own, p2, "approve")
    assert r.status_code == 409 and r.json()["error"]["code"] == "incident_not_confirmed" and net(own)["losses"] == 0


def test_detection_alone_never_gives_a_value(w):
    from app.services import events
    mgr = w.client("manager")
    for cat, obj in (("person_appeared", "person"), ("zone_breach", "person"), ("vehicle_detected", "car")):
        ev, _, _ = events.ingest(w.db, w.org, camera_ref="CAM-01", text="Odam paydo bo'ldi (1 kishi)", occurred_at=now(), key=f"d:{cat}", source="demo", category=cat, object_type=obj)
        w.db.commit()
        i = mgr.get(f"{F}/incidents/{ev.id}").json()
        assert i["suggestion"] is None and i["exposure"] is None, cat
        assert mgr.put(f"{F}/incidents/{ev.id}/exposure", json={"quantity": 2}).status_code == 422                                # qiymatsiz baho yo'q
    i = mgr.put(f"{F}/incidents/{ev.id}/exposure", json={"quantity": 2, "unit_value": "50000", "note": "Qo‘lda kiritilgan"}).json()
    assert i["exposure"]["source"] == "manual" and i["exposure"]["amount"] == "100000.00"
    ev, _, _ = events.ingest(w.db, w.org, camera_ref="CAM-01", text="DEMO", occurred_at=now(), key="d:ppe", source="demo", category="ppe_violation")
    w.db.commit()
    assert mgr.put(f"{F}/incidents/{ev.id}/exposure", json={"quantity": 1, "unit_value": "5"}).json()["error"]["code"] == "not_applicable"
    assert mgr.get(f"{F}/incidents/{goods(w, qty=8, confirm=False)}").json()["suggestion"] is None                                 # hujjat bilan mos: xavf yo'q


def test_parallel_approval_counts_once(w):
    e, res = add(w.client("accountant"), "expense", "700", w.shop, action="submit").json(), []
    cs = [w.client(r) for r in ("owner", "director", "accountant") for _ in range(2)]
    ts = [threading.Thread(target=lambda c=c: res.append(act(c, e, "approve").status_code)) for c in cs]
    [t.start() for t in ts], [t.join() for t in ts]
    assert sorted(res) == [200] + [409] * 5 and net(w.client("owner"))["expenses"] == 700


# ---------- demo muhit ----------
def test_demo_seed_scenarios_and_reset(d, db, a):
    o = d.get(F + "/overview").json()
    t = {k: Decimal(v) for k, v in o["totals"].items()}
    assert t["net"] == t["revenue"] - t["expenses"] and t["expenses"] == t["payroll"] + t["losses"] + t["operating"] and min(t.values()) > 0 and o["comparable"]
    assert sum(Decimal(u["net"]) for u in o["units"]) + Decimal(o["unallocated"]["net"]) == t["net"]
    assert len(o["units"]) == 4 and len(o["months"]) >= 12 and o["exposures"]["count"] == 1 and o["pending"]["losses"]["count"] == 1 and o["draft_payroll"]
    st = d.get(F + "/entries").json()["counts"]
    assert set(st) == {"draft", "pending", "approved", "rejected", "reversed"}
    assert len({e.id for e in db.scalars(select(m.FinanceEntry).where(m.FinanceEntry.origin == "incident"))}) == 3
    # A va B: natija aynan shu summaga o'zgaradi
    for kind, sign in (("income", 1), ("expense", -1)):
        before = net(d)["net"]
        r = d.post(V + "/demo/finance", json={"kind": kind}).json()
        assert net(d)["net"] == before + sign * Decimal(r["amount"])
    # C va D: hujjatli hodisa, xavf bahosi natijani o'zgartirmaydi
    before = net(d)["net"]
    ev = d.post(V + "/demo/event", json={"scenario": "mismatch"}).json()
    s = d.get(f"{F}/incidents/{ev['id']}").json()["suggestion"]
    assert Decimal(s["amount"]) == 3 * 62000 and s["number"]
    d.put(f"{F}/incidents/{ev['id']}/exposure", json={"quantity": s["quantity"], "line_id": s["line_id"]})
    assert net(d)["net"] == before and d.get(F + "/overview").json()["exposures"]["count"] == 2
    # F: ish haqi davri yakunlanganda bitta xarajat
    p = next(x for x in d.get(V + "/payroll/periods").json() if x["status"] == "draft")
    pay = net(d)["payroll"]
    assert d.post(f"{V}/payroll/periods/{p['id']}/finalize", json={}).status_code == 200 and net(d)["payroll"] == pay + Decimal(p["total"])
    # G: tiklash hammasini boshlang'ich holatga qaytaradi, boshqa tashkilotga tegmaydi
    n = db.scalar(select(func.count()).select_from(m.Employee).where(m.Employee.org_id == a.org.id))
    assert d.post(V + "/demo/reset").status_code == 200
    db.expire_all()
    again = d.get(F + "/overview").json()
    assert again["totals"] == o["totals"] and again["exposures"]["amount"] == o["exposures"]["amount"] and db.scalar(select(func.count()).select_from(m.Employee).where(m.Employee.org_id == a.org.id)) == n and demo

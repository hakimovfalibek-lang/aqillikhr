"""Kunbay ish haqi API orqali: ro'yxat, profil, kalendar, ruxsatlar va eksport."""
from datetime import date, datetime, timedelta

import pytest
from conftest import World
from sqlalchemy import select

from app import models as m
from app.services import payroll as pay
from app.timeutil import TASHKENT, today

V = "/api/v1"


def rec(w, day: date, mins: int, state="verified", late=0, out=True, emp=None):
    t = datetime.combine(day, datetime.min.time(), tzinfo=TASHKENT) + timedelta(hours=8)
    w.db.add(m.AttendanceRecord(org_id=w.org.id, employee_id=(emp or w.emp).id, work_date=day, check_in_at=t, check_out_at=t + timedelta(minutes=mins) if out else None, regular_minutes=mins if out else 0,
                                overtime_minutes=0, late_minutes=late, verification=state, check_in_method="manual"))


@pytest.fixture
def last(a):
    """O'tgan oy: 1-kun to'liq, 2-kun yarim, 3-kun juda qisqa, 4-kun tasdiq kutmoqda, 5-kun chiqishsiz, 6-kun rad etilgan."""
    f = (today().replace(day=1) - timedelta(days=1)).replace(day=1)
    a.emp.hired_on = f
    for i, (mins, kw) in enumerate(((480, {"late": 20}), (200, {}), (60, {}), (480, {"state": "pending"}), (0, {"out": False}), (480, {"state": "rejected"}))):
        rec(a, f + timedelta(days=i), mins, **kw)
    a.db.commit()
    return f


def test_calendar_shows_every_day_and_the_calculation(a, last):
    c = a.client("owner")
    r = c.get(f"{V}/employees/{a.emp.id}/calendar?month={last:%Y-%m}").json()
    days = {d["date"]: d["state"] for d in r["days"]}
    assert [days[str(last + timedelta(days=i))] for i in range(8)] == ["full", "half", "short", "pending", "open", "absent", "absent", "absent"]
    n = pay.workdays(last, last.replace(day=28) + timedelta(days=(today().replace(day=1) - last).days - 28), a.shift.work_days)
    assert r["summary"] == {"days_worked": "1.5", "full_days": 1, "half_days": 1, "norm_days": n, "pending_days": "1"} and r["late"] == 1
    assert r["pay"]["base"] == "336000" and r["pay"]["total"] == "336000" and r["pay"]["lines"][0]["days"] == "1.5"        # 224 000 × 1,5
    # Oylik maosh: (maosh ÷ ish kunlari) × kunlar + bonus − ushlanma
    assert c.post(f"{V}/employees/{a.emp.id}/rates", json={"pay_mode": "monthly_by_days", "monthly_salary": str(n * 100_000), "effective_from": str(last)}).status_code == 201
    end = today().replace(day=1) - timedelta(days=1)
    p = c.post(V + "/payroll/periods", json={"name": "Sinov", "start_date": str(last), "end_date": str(end)}).json()
    for kind, amount in (("bonus", 50_000), ("deduction", 20_000)):
        p = c.post(f"{V}/payroll/periods/{p['id']}/adjustments", json={"employee_id": str(a.emp.id), "kind": kind, "amount": amount, "reason": "sinov"}).json()
    x = p["records"][0]
    assert (x["days_worked"], x["full_days"], x["half_days"], x["norm_days"], x["overtime_amount"]) == ("1.5", 1, 1, n, "0") and x["base_amount"] == "150000" and float(x["total_amount"]) == 180_000
    assert p["method"] == "daily" and {"short_days", "pending", "open"} <= {w["code"] for w in p["warnings"]}
    q = c.get(f"{V}/employees/{a.emp.id}/calendar?month={last:%Y-%m}").json()["pay"]
    assert (q["base"], float(q["bonus"]), float(q["deduction"]), float(q["total"])) == ("150000", 50_000, 20_000, 180_000) and q["lines"][0]["norm"] == n
    for bad in ("2026-13", "abc", "2026-1"):
        assert c.get(f"{V}/employees/{a.emp.id}/calendar?month={bad}").status_code == 422


def test_list_shows_days_rate_and_salary_by_role(a):
    d = today()
    rec(a, d.replace(day=1), 480)
    a.db.commit()
    x = a.client("owner").get(V + "/employees").json()[0]
    assert x["days"]["days_worked"] == "1" and x["days"]["norm_days"] == pay.workdays(d.replace(day=1), (d.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1), a.shift.work_days)
    assert x["pay_mode"] == "daily" and x["daily_rate"] == "224000" and x["month_pay"] == "224000" and x["converted"] is False
    man = a.client("manager")                                 # menejer davomatni ko'radi, pulni emas
    y = man.get(V + "/employees").json()[0]
    assert y["days"]["days_worked"] == "1" and not {"daily_rate", "monthly_salary", "month_pay", "hourly_rate", "pay_mode"} & set(y)
    cal = man.get(f"{V}/employees/{a.emp.id}/calendar").json()
    assert "pay" not in cal and cal["summary"]["days_worked"] == "1"
    assert a.client("accountant").get(f"{V}/employees/{a.emp.id}/calendar").status_code in (200, 403)
    b = World(a.db, "beta")
    assert b.client("owner").get(f"{V}/employees/{a.emp.id}/calendar").status_code == 404


def test_rate_input_is_explicit(a):
    c, u = a.client("hr"), f"{V}/employees/{a.emp.id}/rates"
    day = {"effective_from": str(today())}
    for bad in ({}, {"hourly_rate": 28000}, {"pay_mode": "monthly_by_days", "daily_rate": 200000}, {"daily_rate": -1}, {"pay_mode": "hourly", "daily_rate": 1}):
        assert c.post(u, json={**day, **bad}).status_code == 422, bad
    assert "Soatlik stavka endi ishlatilmaydi" in c.post(u, json={**day, "hourly_rate": 28000}).json()["error"]["message"]
    assert c.post(u, json={**day, "daily_rate": 250000}).json()["rates"][0]["daily_rate"] == "250000"
    r = c.post(V + "/employees", json={"code": "X-9", "full_name": "Yangi Xodim", "pay_mode": "monthly_by_days", "monthly_salary": 5_000_000})
    assert r.status_code == 201 and r.json()["monthly_salary"] == "5000000.00" and int(r.json()["daily_rate"]) > 150_000
    log = a.db.scalars(select(m.AuditLog).where(m.AuditLog.action == "employee.rate").order_by(m.AuditLog.id.desc())).first()
    assert log.changes["stavka"]["yangi"] == {"pay_mode": "daily", "daily_rate": "250000"}


def test_half_day_rule_is_an_org_setting(a, last):
    c = a.client("owner")
    s = lambda **k: c.put(V + "/organization", json={"name": "Alfa", "settings": k})  # noqa: E731
    assert s(full_day_minutes=200, half_day_minutes=60).status_code == 200
    r = c.get(f"{V}/employees/{a.emp.id}/calendar?month={last:%Y-%m}").json()
    assert [d["state"] for d in r["days"][:3]] == ["full", "full", "half"] and r["summary"]["days_worked"] == "2.5"
    assert s(full_day_minutes=200, half_day_minutes=300).status_code == 422


def test_dashboard_attendance_and_month_fund(a, monkeypatch):
    """Bosh sahifa: keldi / kechikdi / kelmadi va joriy oyning kunbay fondi."""
    from app.services import dashboard
    noon = datetime.combine(today(), datetime.min.time(), tzinfo=TASHKENT) + timedelta(hours=12)
    monkeypatch.setattr(dashboard, "now", lambda: noon)
    for i, late in enumerate((0, 25, None, None, None), 2):
        e = m.Employee(org_id=a.org.id, code=f"X-{i}", full_name=f"Xodim {i}", shift_id=a.shift.id if i < 6 else None, status="on_leave" if i == 5 else "active")
        a.db.add(e)
        a.db.flush()
        if late is not None:
            rec(a, today(), 0, late=late, out=False, emp=e)
    rec(a, today().replace(day=1), 480)
    a.db.commit()
    d = a.client("owner").get(V + "/dashboard").json()
    came = 2 + (today().day == 1)
    assert (d["attendance"]["today"], d["attendance"]["late"], d["attendance"]["absent"], d["attendance"]["waiting"]) == (came, 1, 4 - came, 0)    # ta'tildagi va smenasiz xodim "kelmagan" emas
    assert d["month_pay"]["total"] == "224000" and d["month_pay"]["days"] == "1"
    monkeypatch.setattr(dashboard, "now", lambda: noon - timedelta(hours=5))
    assert a.client("owner").get(V + "/dashboard").json()["attendance"]["waiting"] == 4 - came
    assert "month_pay" not in a.client("manager").get(V + "/dashboard").json()

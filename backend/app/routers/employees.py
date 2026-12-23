import calendar
import uuid
from datetime import date, timedelta
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, or_, select

from .. import audit, models as m
from ..audit import plain
from ..deps import Ctx, get_owned, require
from ..errors import conflict, invalid
from ..orgsettings import org_settings
from ..services import payroll as pay
from ..timeutil import now, today
from .org import Code, Text

router = APIRouter(prefix="/employees", tags=["Xodimlar"])
Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None


class EmployeeIn(BaseModel):
    code: Code
    full_name: Text
    position: Short = None
    department: Short = None
    phone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] | None = None
    status: Literal["active", "on_leave", "terminated"] = "active"
    hired_on: date | None = None
    warehouse_id: uuid.UUID | None = None
    shift_id: uuid.UUID | None = None
    finance_unit_id: uuid.UUID | None = None   # ish haqi xarajati yoziladigan bo'linma (demo moliya moduli)


Money = Annotated[Decimal, Field(ge=0, le=Decimal("10000000000"), decimal_places=2)]


class PayIn(BaseModel):
    """Ish haqi turi: daily — kunlik stavka, monthly_by_days — oylik maosh shu oydagi ish kunlariga bo'linadi."""
    pay_mode: Literal["daily", "monthly_by_days"] = "daily"
    daily_rate: Money | None = None
    monthly_salary: Money | None = None
    hourly_rate: Money | None = Field(default=None, deprecated=True, description="Eskirgan (2.2 gacha). Hisob kunbay: daily_rate yoki monthly_salary yuboring")

    def values(self) -> dict | None:
        """Tanlangan turga mos bitta summa. Hech narsa yuborilmagan bo'lsa None."""
        k = "daily_rate" if self.pay_mode == "daily" else "monthly_salary"
        if (v := getattr(self, k)) is not None:
            return {"pay_mode": self.pay_mode, "daily_rate": None, "monthly_salary": None, "converted": False, k: v}
        if any(self.__dict__[x] is not None for x in ("hourly_rate", "daily_rate", "monthly_salary")):
            raise invalid(k, "Kunlik stavka yoki oylik maoshni kiriting. Soatlik stavka endi ishlatilmaydi.")
        return None


class EmployeeCreate(EmployeeIn, PayIn):
    pass


class RateIn(PayIn):
    effective_from: date


def pay_out(r: m.EmployeeRate | None, day: date, week: list[int]) -> dict:
    if r is None:
        return {"pay_mode": None, "daily_rate": None, "monthly_salary": None, "converted": False}
    p = pay.Rate(r.effective_from, r.pay_mode, r.daily_rate if r.pay_mode == "daily" else r.monthly_salary)
    return {"pay_mode": r.pay_mode, "daily_rate": pay.money(pay.daily_price(p, day, week)), "monthly_salary": r.monthly_salary, "converted": r.converted}


def current_rates(ctx: Ctx) -> dict[uuid.UUID, m.EmployeeRate]:
    R = m.EmployeeRate
    rows = ctx.db.scalars(select(R).where(R.org_id == ctx.org.id, R.effective_from <= today()).order_by(R.employee_id, R.effective_from.desc()).distinct(R.employee_id))
    return {r.employee_id: r for r in rows}


def out(ctx: Ctx, e: m.Employee, rates: dict, month: dict | None = None) -> dict:
    d = {"id": e.id, "code": e.code, "full_name": e.full_name, "position": e.position, "department": e.department, "phone": e.phone, "status": e.status,
         "hired_on": e.hired_on, "warehouse_id": e.warehouse_id, "warehouse": e.warehouse.name if e.warehouse else None, "shift_id": e.shift_id,
         "shift": e.shift.name if e.shift else None, "finance_unit_id": e.finance_unit_id}
    if ctx.can("salary.view"):
        r = rates.get(e.id)
        d |= pay_out(r, today(), pay.week_of(e)) | {"hourly_rate": r.hourly_rate if r else None}
    if month:
        d["days"] = {k: month[k] for k in ("days_worked", "full_days", "half_days", "norm_days", "pending_days")}
        if ctx.can("salary.view"):
            d["month_pay"] = month["base"]
    return plain(d)


@router.get("")
def list_employees(ctx: Ctx = require("employees.view"), q: Annotated[str | None, Query(max_length=80)] = None, status: str | None = None,
                   warehouse_id: uuid.UUID | None = None) -> list[dict]:
    E = m.Employee
    query = select(E).where(E.org_id == ctx.org.id)
    if q:
        query = query.where(or_(*(c.icontains(q, autoescape=True) for c in (E.full_name, E.code, E.position, E.department))))
    if status:
        query = query.where(E.status == status)
    if warehouse_id:
        query = query.where(E.warehouse_id == warehouse_id)
    rates = current_rates(ctx) if ctx.can("salary.view") else {}
    emps = list(ctx.db.scalars(query.order_by(E.full_name).limit(2000)))
    months = pay.month_summary(ctx.db, ctx.org, emps, today()) if ctx.can("attendance.view") else {}
    return [out(ctx, e, rates, months.get(e.id)) for e in emps]


def _refs(ctx: Ctx, data: EmployeeIn) -> None:
    if data.warehouse_id:
        get_owned(ctx, m.Warehouse, data.warehouse_id, "Ombor")
    if data.shift_id:
        get_owned(ctx, m.Shift, data.shift_id, "Smena")
    if data.finance_unit_id:
        get_owned(ctx, m.FinanceUnit, data.finance_unit_id, "Bo‘linma")


@router.post("", status_code=201)
def create(data: EmployeeCreate, ctx: Ctx = require("employees.manage")) -> dict:
    _refs(ctx, data)
    rate = data.values()
    e = m.Employee(org_id=ctx.org.id, **data.model_dump(include=set(EmployeeIn.model_fields)))
    ctx.db.add(e)
    ctx.db.flush()
    if rate:
        ctx.db.add(m.EmployeeRate(org_id=ctx.org.id, employee_id=e.id, effective_from=data.hired_on or today().replace(day=1), created_by=ctx.user.id, **rate))
    audit.log(ctx, "employee.create", "employee", e.id, f"Xodim qo‘shildi: {e.full_name}")
    ctx.db.commit()
    return out(ctx, e, current_rates(ctx))


@router.put("/{eid}")
def update(eid: uuid.UUID, data: EmployeeIn, ctx: Ctx = require("employees.manage")) -> dict:
    e = get_owned(ctx, m.Employee, eid, "Xodim")
    _refs(ctx, data)
    keep = {"finance_unit_id"} - data.model_fields_set   # eski mijoz bu maydonni bilmaydi: yubormasa, biriktirish o'zgarmaydi
    diff = audit.apply(e, data.model_dump(exclude=keep))
    if e.status == "terminated" and "status" in diff:
        # Ishdan bo'shaganda biometrik shablon darhol o'chiriladi
        for t in ctx.db.scalars(select(m.FaceTemplate).where(m.FaceTemplate.employee_id == e.id)):
            ctx.db.delete(t)
        for c in ctx.db.scalars(select(m.FaceConsent).where(m.FaceConsent.employee_id == e.id, m.FaceConsent.revoked_at.is_(None))):
            c.revoked_at = now()
    audit.log(ctx, "employee.update", "employee", e.id, f"Xodim yangilandi: {e.full_name}", diff)
    ctx.db.commit()
    ctx.db.refresh(e)
    return out(ctx, e, current_rates(ctx))


@router.get("/{eid}")
def profile(eid: uuid.UUID, ctx: Ctx = require("employees.view")) -> dict:
    e = get_owned(ctx, m.Employee, eid, "Xodim")
    A = m.AttendanceRecord
    d = out(ctx, e, current_rates(ctx))
    month = today().replace(day=1)
    if ctx.can("attendance.view"):
        row = ctx.db.execute(select(func.count(func.distinct(A.work_date)), func.coalesce(func.sum(A.regular_minutes), 0), func.coalesce(func.sum(A.overtime_minutes), 0),
                                    func.count().filter(A.late_minutes > 0)).where(A.employee_id == e.id, A.org_id == ctx.org.id, A.work_date >= month, A.verification == "verified")).one()
        sm = pay.month_summary(ctx.db, ctx.org, [e], today())[e.id]
        d["days"] = plain({k: sm[k] for k in ("days_worked", "full_days", "half_days", "norm_days", "pending_days")})
        if ctx.can("salary.view"):
            d["month_pay"] = plain(sm["base"])
        d["month"] = {"days": row[0], "regular_minutes": row[1], "overtime_minutes": row[2], "late_count": row[3]}
    if ctx.can("salary.view"):
        R = m.EmployeeRate
        d["rates"] = plain([{"effective_from": r.effective_from, "hourly_rate": r.hourly_rate, **pay_out(r, max(r.effective_from, today()), pay.week_of(e))} for r in
                            ctx.db.scalars(select(R).where(R.employee_id == e.id, R.org_id == ctx.org.id).order_by(R.effective_from.desc()))])
    if ctx.can("biometrics.manage"):
        c = ctx.db.scalars(select(m.FaceConsent).where(m.FaceConsent.employee_id == e.id, m.FaceConsent.revoked_at.is_(None))).first()
        t = ctx.db.scalars(select(m.FaceTemplate).where(m.FaceTemplate.employee_id == e.id)).first()
        d["biometrics"] = plain({"consent": {"granted_at": c.granted_at, "document_ref": c.document_ref} if c else None,
                                 "template": {"created_at": t.created_at, "expires_at": t.expires_at, "model": t.model} if t else None})
    return d


@router.get("/{eid}/calendar", summary="Oylik davomat kalendari va kunbay hisob")
def month_calendar(eid: uuid.UUID, ctx: Ctx = require("employees.view", "attendance.view"), month: Annotated[str | None, Query(pattern=r"^20\d\d-(0[1-9]|1[0-2])$")] = None) -> dict:
    """Har kunning holati: full | half | short (haq yo'q) | open (chiqish yo'q) | pending | absent | off | future."""
    e, cfg, t = get_owned(ctx, m.Employee, eid, "Xodim"), org_settings(ctx.org), today()
    a = date.fromisoformat(f"{month}-01") if month else t.replace(day=1)
    b = a.replace(day=calendar.monthrange(a.year, a.month)[1])
    A, week, rates = m.AttendanceRecord, pay.week_of(e), pay.rates_of(ctx.db, ctx.org.id, {e.id})[e.id]
    recs: dict[date, list] = {}
    for x in ctx.db.scalars(select(A).where(A.org_id == ctx.org.id, A.employee_id == e.id, A.work_date.between(a, b), A.verification != "rejected").order_by(A.check_in_at)):
        recs.setdefault(x.work_date, []).append(x)
    days = []
    for i in range((b - a).days + 1):
        d = a + timedelta(days=i)
        xs, work = recs.get(d, []), d.isoweekday() in week
        mins = sum(x.regular_minutes + x.overtime_minutes for x in xs)
        w = pay.weight(mins, cfg)
        state = ("open" if any(x.check_out_at is None for x in xs) else "pending" if any(x.verification == "pending" for x in xs) else {pay.FULL: "full", pay.HALF: "half"}.get(w, "short")) if xs else (
            "future" if d > t or d == t and work else "off" if not work or e.hired_on and d < e.hired_on else "absent")
        days.append({"date": d, "state": state, "minutes": mins, "late_minutes": max((x.late_minutes for x in xs), default=0), "in": xs[0].check_in_at if xs else None, "out": xs[-1].check_out_at if xs else None})
    out_ = {"month": f"{a:%Y-%m}", "days": days, "summary": {k: v for k, v in pay.month_summary(ctx.db, ctx.org, [e], a)[e.id].items() if k not in ("base", "missing_rate")},
            "absent": sum(x["state"] == "absent" for x in days), "late": sum(x["late_minutes"] > 0 for x in days), "full_day_minutes": cfg.full_day_minutes, "half_day_minutes": cfg.half_day_minutes}
    if ctx.can("salary.view"):
        c = pay.calculate(pay.worked(ctx.db, ctx.org.id, a, b, ids={e.id})[e.id], rates, cfg, week)
        J, P = m.PayrollAdjustment, m.PayrollPeriod      # bonus va ushlanma: shu oy ichidagi ish haqi davrlaridan
        adj = dict(ctx.db.execute(select(J.kind, func.sum(J.amount)).join(P, P.id == J.period_id).where(J.org_id == ctx.org.id, J.employee_id == e.id, P.start_date >= a, P.end_date <= b).group_by(J.kind)).tuples().all())
        bonus, ded = adj.get("bonus", Decimal(0)), adj.get("deduction", Decimal(0))
        out_["pay"] = {"lines": c.lines, "base": c.base, "bonus": bonus, "deduction": ded, "total": c.base + bonus - ded, "missing_rate": c.missing_rate}
    return plain(out_)


@router.post("/{eid}/rates", status_code=201)
def set_rate(eid: uuid.UUID, data: RateIn, ctx: Ctx = require("employees.manage", "salary.view")) -> dict:
    e = get_owned(ctx, m.Employee, eid, "Xodim")
    new = data.values()
    if new is None:
        raise invalid("daily_rate" if data.pay_mode == "daily" else "monthly_salary", "Summani kiriting.")
    P = m.PayrollPeriod
    closed = ctx.db.scalar(select(P.name).where(P.org_id == ctx.org.id, P.status == "finalized", P.end_date >= data.effective_from).limit(1))
    if closed:
        raise conflict(f"Stavka sanasi yakunlangan davrga (“{closed}”) to‘g‘ri keladi. Keyingi sanani tanlang.", "payroll_locked")
    R = m.EmployeeRate
    r = ctx.db.scalars(select(R).where(R.employee_id == e.id, R.effective_from == data.effective_from)).first()
    old = {k: getattr(r, k) for k in ("pay_mode", "daily_rate", "monthly_salary")} if r else None
    if r is None:
        r = R(org_id=ctx.org.id, employee_id=e.id, effective_from=data.effective_from, created_by=ctx.user.id)
        ctx.db.add(r)
    for k, v in new.items():
        setattr(r, k, v)
    audit.log(ctx, "employee.rate", "employee", e.id, f"Stavka belgilandi: {e.full_name}", {"stavka": {"eski": old, "yangi": {k: v for k, v in new.items() if k != "converted" and v is not None}}, "sana": data.effective_from})
    ctx.db.commit()
    return profile(eid, ctx)



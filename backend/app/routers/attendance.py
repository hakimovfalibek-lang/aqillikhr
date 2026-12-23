import uuid
from datetime import date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, Field, StringConstraints, field_validator
from sqlalchemy import func, select

from .. import audit, models as m
from ..audit import plain
from ..deps import Ctx, get_owned, require
from ..errors import conflict, invalid
from ..listing import Order, Sort, ordered
from ..orgsettings import org_settings
from ..services import attendance as svc, exports, payroll
from ..timeutil import aware, fmt, now, today

router = APIRouter(prefix="/attendance", tags=["Davomat"])
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]


class ClockIn(BaseModel):
    employee_id: uuid.UUID
    action: Literal["in", "out"]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


class RecordIn(BaseModel):
    employee_id: uuid.UUID
    check_in_at: datetime
    check_out_at: datetime | None = None
    reason: Reason
    _tz = field_validator("check_in_at", "check_out_at")(lambda v: aware(v) if v else v)


class CorrectionIn(BaseModel):
    check_in_at: datetime
    check_out_at: datetime | None = None
    reason: Reason
    _tz = field_validator("check_in_at", "check_out_at")(lambda v: aware(v) if v else v)


class VerifyIn(BaseModel):
    verification: Literal["verified", "rejected"]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


class VerifyManyIn(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=200)


def out(a: m.AttendanceRecord, corrections: int = 0) -> dict:
    stale = a.check_out_at is None and now() - a.check_in_at > svc.MAX_SHIFT
    return {"id": a.id, "employee_id": a.employee_id, "employee": a.employee.full_name, "employee_code": a.employee.code, "position": a.employee.position,
            "shift": a.shift.name if a.shift else None, "work_date": a.work_date, "check_in_at": a.check_in_at, "check_out_at": a.check_out_at,
            "check_in_method": a.check_in_method, "check_out_method": a.check_out_method, "verification": a.verification, "late_minutes": a.late_minutes,
            "regular_minutes": a.regular_minutes, "overtime_minutes": a.overtime_minutes, "note": a.note, "corrections": corrections,
            "missing_checkout": stale}


def _query(ctx: Ctx, date_from: date, date_to: date, employee_id, warehouse_id, verification, late):
    if (date_to - date_from).days > 366 or date_to < date_from:
        raise invalid("date_to", "Sana oralig‘i noto‘g‘ri (ko‘pi bilan 1 yil).")
    A = m.AttendanceRecord
    q = select(A).where(A.org_id == ctx.org.id, A.work_date.between(date_from, date_to))
    if employee_id:
        q = q.where(A.employee_id == employee_id)
    if warehouse_id:
        q = q.where(A.warehouse_id == warehouse_id)
    if verification:
        q = q.where(A.verification == verification)
    if late:
        q = q.where(A.late_minutes > 0)
    return q.order_by(A.work_date.desc(), A.check_in_at.desc())


@router.get("")
def list_records(ctx: Ctx = require("attendance.view"), date_from: date | None = None, date_to: date | None = None, employee_id: uuid.UUID | None = None,
                 warehouse_id: uuid.UUID | None = None, verification: str | None = None, late: bool = False, page: Annotated[int, Query(ge=1, le=10_000)] = 1,
                 sort: Sort = None, order: Order = "desc") -> dict:
    A, d0, d1 = m.AttendanceRecord, date_from or today(), date_to or today()
    q = _query(ctx, d0, d1, employee_id, warehouse_id, verification, late)
    total = ctx.db.scalar(select(func.count()).select_from(q.order_by(None).subquery()))
    if sort:
        E = m.Employee
        cols = {"date": A.work_date, "employee": E.full_name, "in": A.check_in_at, "out": A.check_out_at, "regular": A.regular_minutes, "overtime": A.overtime_minutes, "status": A.verification}
        q = q.join(E, E.id == A.employee_id).order_by(None).order_by(*ordered(cols, sort, order, A.work_date.desc(), A.check_in_at.desc()))
    rows = list(ctx.db.scalars(q.offset((page - 1) * 50).limit(50)))
    C = m.AttendanceCorrection
    cnt = dict(ctx.db.execute(select(C.attendance_id, func.count()).where(C.attendance_id.in_([r.id for r in rows])).group_by(C.attendance_id)).tuples().all())
    return {"total": total, "page": page, "page_size": 50, "items": plain([out(r, cnt.get(r.id, 0)) for r in rows])}


@router.get("/board")
def board(ctx: Ctx = require("attendance.view")) -> list[dict]:
    """Bugungi taxta: har faol xodimning joriy holati."""
    A = m.AttendanceRecord
    recs: dict[uuid.UUID, m.AttendanceRecord] = {}
    for a in ctx.db.scalars(select(A).where(A.org_id == ctx.org.id, A.verification != "rejected",
                                            (A.work_date == today()) | (A.check_out_at.is_(None) & (A.check_in_at > now() - svc.MAX_SHIFT))).order_by(A.check_in_at)):
        recs[a.employee_id] = a
    res = []
    for e in ctx.db.scalars(select(m.Employee).where(m.Employee.org_id == ctx.org.id, m.Employee.status == "active").order_by(m.Employee.full_name)):
        a = recs.get(e.id)
        state = "absent" if a is None else "left" if a.check_out_at else "late" if a.late_minutes else "working"
        res.append({"employee_id": e.id, "employee": e.full_name, "code": e.code, "position": e.position, "shift": e.shift.name if e.shift else None,
                    "state": state, "record": out(a) if a else None})
    return plain(res)


@router.post("/clock", status_code=201)
def clock(data: ClockIn, ctx: Ctx = require("attendance.manage")) -> dict:
    get_owned(ctx, m.Employee, data.employee_id, "Xodim")
    payroll.ensure_unlocked(ctx.db, ctx.org.id, today())
    rec, act = svc.clock(ctx.db, ctx.org, org_settings(ctx.org), data.employee_id, at=now(), method="manual", verified_by=ctx.user.id, action=data.action, note=data.note)
    audit.log(ctx, "attendance.clock", "attendance", rec.id, f"{rec.employee.full_name}: {'kirish' if act == 'in' else 'chiqish'} qo‘lda qayd etildi")
    ctx.db.commit()
    return plain(out(rec))


@router.post("", status_code=201)
def create(data: RecordIn, ctx: Ctx = require("attendance.manage")) -> dict:
    """O'tgan kun uchun yozuv (masalan, terminal ishlamaganda)."""
    emp = svc.lock_employee(ctx.db, ctx.org.id, data.employee_id)
    svc.validate_times(ctx.db, emp.id, data.check_in_at, data.check_out_at)
    rec = m.AttendanceRecord(org_id=ctx.org.id, employee_id=emp.id, warehouse_id=emp.warehouse_id, shift_id=emp.shift_id, work_date=today(),
                             check_in_at=data.check_in_at, check_out_at=data.check_out_at, check_in_method="manual",
                             check_out_method="manual" if data.check_out_at else None, verification="verified", verified_by=ctx.user.id, verified_at=now(), note=data.reason)
    svc.recompute(rec, emp.shift, org_settings(ctx.org))
    payroll.ensure_unlocked(ctx.db, ctx.org.id, rec.work_date)
    ctx.db.add(rec)
    ctx.db.flush()
    audit.log(ctx, "attendance.create", "attendance", rec.id, f"{emp.full_name}: davomat qo‘lda kiritildi ({rec.work_date:%d.%m.%Y})", {"sabab": data.reason})
    ctx.db.commit()
    return plain(out(rec))


@router.put("/{aid}")
def correct(aid: uuid.UUID, data: CorrectionIn, ctx: Ctx = require("attendance.manage")) -> dict:
    rec = get_owned(ctx, m.AttendanceRecord, aid, "Davomat yozuvi", lock=True)
    svc.lock_employee(ctx.db, ctx.org.id, rec.employee_id)
    svc.validate_times(ctx.db, rec.employee_id, data.check_in_at, data.check_out_at, exclude=rec.id)
    keys = ("check_in_at", "check_out_at", "verification", "late_minutes", "regular_minutes", "overtime_minutes")
    before, old_day = {k: plain(getattr(rec, k)) for k in keys}, rec.work_date
    if data.check_in_at != rec.check_in_at:
        rec.check_in_at, rec.check_in_method = data.check_in_at, "manual"
    if data.check_out_at != rec.check_out_at:
        rec.check_out_at, rec.check_out_method = data.check_out_at, "manual" if data.check_out_at else None
    rec.verification, rec.verified_by, rec.verified_at = "verified", ctx.user.id, now()
    svc.recompute(rec, rec.shift, org_settings(ctx.org))
    payroll.ensure_unlocked(ctx.db, ctx.org.id, old_day, rec.work_date)
    after = {k: plain(getattr(rec, k)) for k in keys}
    ctx.db.add(m.AttendanceCorrection(org_id=ctx.org.id, attendance_id=rec.id, before=before, after=after, reason=data.reason, user_id=ctx.user.id))
    audit.log(ctx, "attendance.correct", "attendance", rec.id, f"{rec.employee.full_name}: davomat tuzatildi ({rec.work_date:%d.%m.%Y})", {"eski": before, "yangi": after, "sabab": data.reason})
    ctx.db.commit()
    return plain(out(rec, 1))


@router.post("/{aid}/verify")
def verify(aid: uuid.UUID, data: VerifyIn, ctx: Ctx = require("attendance.manage")) -> dict:
    rec = get_owned(ctx, m.AttendanceRecord, aid, "Davomat yozuvi", lock=True)
    payroll.ensure_unlocked(ctx.db, ctx.org.id, rec.work_date)
    if data.verification == "rejected" and not data.reason:
        raise invalid("reason", "Rad etish sababini yozing.")
    if rec.verification == "rejected" and data.verification == "verified":
        svc.validate_times(ctx.db, rec.employee_id, rec.check_in_at, rec.check_out_at, exclude=rec.id)
    if rec.verification == data.verification:
        raise conflict("Yozuv allaqachon shu holatda.")
    before = {"verification": rec.verification}
    rec.verification, rec.verified_by, rec.verified_at = data.verification, ctx.user.id, now()
    ctx.db.add(m.AttendanceCorrection(org_id=ctx.org.id, attendance_id=rec.id, before=before, after={"verification": rec.verification},
                                      reason=data.reason or "Tasdiqlandi", user_id=ctx.user.id))
    audit.log(ctx, "attendance.verify", "attendance", rec.id, f"{rec.employee.full_name}: davomat {'tasdiqlandi' if rec.verification == 'verified' else 'rad etildi'}", {**before, "sabab": data.reason})
    ctx.db.commit()
    return plain(out(rec, 1))


@router.post("/verify-many")
def verify_many(data: VerifyManyIn, ctx: Ctx = require("attendance.manage")) -> dict:
    """Tanlangan yozuvlarni birga tasdiqlaydi. Chiqishi yo'q yoki tasdiq kutmayotganlar o'tkazib yuboriladi."""
    A, t = m.AttendanceRecord, now()
    rows = list(ctx.db.scalars(select(A).where(A.org_id == ctx.org.id, A.id.in_(data.ids), A.verification == "pending", A.check_out_at.is_not(None)).order_by(A.id).with_for_update(of=A)))
    payroll.ensure_unlocked(ctx.db, ctx.org.id, *{r.work_date for r in rows})
    for r in rows:
        r.verification, r.verified_by, r.verified_at = "verified", ctx.user.id, t
        ctx.db.add(m.AttendanceCorrection(org_id=ctx.org.id, attendance_id=r.id, before={"verification": "pending"}, after={"verification": "verified"}, reason="Tasdiqlandi", user_id=ctx.user.id))
        audit.log(ctx, "attendance.verify", "attendance", r.id, f"{r.employee.full_name}: davomat tasdiqlandi ({r.work_date:%d.%m.%Y})", {"verification": "pending"})
    ctx.db.commit()
    return {"verified": len(rows), "skipped": len(set(data.ids)) - len(rows)}


@router.get("/{aid}/corrections")
def corrections(aid: uuid.UUID, ctx: Ctx = require("attendance.view")) -> list[dict]:
    get_owned(ctx, m.AttendanceRecord, aid, "Davomat yozuvi")
    C = m.AttendanceCorrection
    return plain([{"id": c.id, "before": c.before, "after": c.after, "reason": c.reason, "user": c.user.full_name if c.user else None, "created_at": c.created_at}
                  for c in ctx.db.scalars(select(C).where(C.attendance_id == aid, C.org_id == ctx.org.id).order_by(C.created_at.desc()))])


@router.get("/export.xlsx")
def export(ctx: Ctx = require("attendance.view"), date_from: date | None = None, date_to: date | None = None) -> Response:
    d1 = date_to or today()
    d0 = date_from or d1 - timedelta(days=30)
    label = {"verified": "Tasdiqlangan", "pending": "Kutilmoqda", "rejected": "Rad etilgan"}
    rows = [[f"{a.work_date:%d.%m.%Y}", a.employee.code, a.employee.full_name, a.shift.name if a.shift else "", fmt(a.check_in_at, "%H:%M"), fmt(a.check_out_at, "%H:%M"),
             a.late_minutes, exports.hours(a.regular_minutes), exports.hours(a.overtime_minutes), label[a.verification]]
            for a in ctx.db.scalars(_query(ctx, d0, d1, None, None, None, False).limit(20000))]
    data = exports.table_xlsx("Davomat hisoboti", [f"{ctx.org.name}{' — DEMO MA’LUMOTLAR' if ctx.org.is_demo else ''}", f"{d0:%d.%m.%Y} – {d1:%d.%m.%Y}"],
                              ["Sana", "Kod", "Xodim", "Smena", "Kirish", "Chiqish", "Kechikish, daq", "Soat", "Qo‘shimcha soat", "Holat"], rows, [12, 10, 30, 18, 10, 10, 14, 10, 14, 16])
    audit.log(ctx, "attendance.export", "attendance", None, f"Davomat eksport qilindi ({len(rows)} qator)")
    ctx.db.commit()
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="davomat_{d0}_{d1}.xlsx"'})

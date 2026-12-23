import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select

from .. import audit, models as m
from ..audit import plain
from ..deps import Ctx, get_owned, require
from ..errors import AppError, conflict, invalid
from ..orgsettings import org_settings
from ..services import alerts, exports, finance, payroll as svc
from ..timeutil import now, today

router = APIRouter(prefix="/payroll", tags=["Ish haqi"])


class PeriodIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
    start_date: date
    end_date: date
    overtime_multiplier: Decimal | None = Field(default=None, ge=1, le=5, decimal_places=2, description="Eskirgan: hisob kunbay, qiymat ishlatilmaydi")


class AdjustmentIn(BaseModel):
    employee_id: uuid.UUID
    kind: Literal["bonus", "deduction"]
    amount: Decimal = Field(gt=0, le=Decimal("10000000000"), decimal_places=2)
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]


class FinalizeIn(BaseModel):
    acknowledge_warnings: bool = False


def brief(p: m.PayrollPeriod) -> dict:
    return {"id": p.id, "name": p.name, "start_date": p.start_date, "end_date": p.end_date, "status": p.status, "overtime_multiplier": p.overtime_multiplier, "method": p.method,
            "employees": len(p.records), "total": sum((r.total_amount for r in p.records), Decimal(0)), "calculated_at": p.calculated_at, "finalized_at": p.finalized_at}


def full(ctx: Ctx, p: m.PayrollPeriod) -> dict:
    A = m.PayrollAdjustment
    names = {r.employee_id: r.employee_name for r in p.records}
    cols = ("employee_id", "employee_code", "employee_name", "position", "days_worked", "full_days", "half_days", "norm_days", "regular_minutes", "overtime_minutes", "rates", "base_amount", "overtime_amount",
            "bonus_amount", "deduction_amount", "total_amount")
    return plain({**brief(p), "warnings": p.warnings, "records": [{k: getattr(r, k) for k in cols} | {"days_worked": svc.tidy(r.days_worked)} for r in p.records],
                  "adjustments": [{"id": a.id, "employee_id": a.employee_id, "employee": names.get(a.employee_id), "kind": a.kind, "amount": a.amount, "reason": a.reason, "created_at": a.created_at}
                                  for a in ctx.db.scalars(select(A).where(A.period_id == p.id, A.org_id == ctx.org.id).order_by(A.created_at))]})


@router.get("/periods")
def periods(ctx: Ctx = require("payroll.view")) -> list[dict]:
    P = m.PayrollPeriod
    return plain([brief(p) for p in ctx.db.scalars(select(P).where(P.org_id == ctx.org.id).order_by(P.start_date.desc()))])


@router.post("/periods", status_code=201)
def create(data: PeriodIn, ctx: Ctx = require("payroll.manage")) -> dict:
    if data.end_date < data.start_date or (data.end_date - data.start_date).days > 92:
        raise invalid("end_date", "Davr 1 kundan 3 oygacha bo‘lishi kerak.")
    P = m.PayrollPeriod
    clash = ctx.db.scalars(select(P).where(P.org_id == ctx.org.id, P.start_date <= data.end_date, P.end_date >= data.start_date)).first()
    if clash:
        raise conflict(f"Davr “{clash.name}” bilan kesishadi. Bir kun ikki marta hisoblanmasligi kerak.", "period_overlap")
    p = P(org_id=ctx.org.id, name=data.name, start_date=data.start_date, end_date=data.end_date,
          overtime_multiplier=data.overtime_multiplier or org_settings(ctx.org).overtime_multiplier)
    ctx.db.add(p)
    ctx.db.flush()
    svc.recalculate(ctx.db, p)
    audit.log(ctx, "payroll.create", "payroll_period", p.id, f"Ish haqi davri yaratildi: {p.name}")
    ctx.db.commit()
    return full(ctx, p)


def draft(ctx: Ctx, pid: uuid.UUID) -> m.PayrollPeriod:
    p = get_owned(ctx, m.PayrollPeriod, pid, "Davr", lock=True)
    if p.status != "draft":
        raise conflict("Davr yakunlangan, o‘zgartirib bo‘lmaydi.", "finalized")
    return p


@router.get("/periods/{pid}")
def get_period(pid: uuid.UUID, ctx: Ctx = require("payroll.view")) -> dict:
    return full(ctx, get_owned(ctx, m.PayrollPeriod, pid, "Davr"))


@router.post("/periods/{pid}/recalculate")
def recalc(pid: uuid.UUID, ctx: Ctx = require("payroll.manage")) -> dict:
    p = draft(ctx, pid)
    svc.recalculate(ctx.db, p)
    audit.log(ctx, "payroll.recalculate", "payroll_period", p.id, f"Qayta hisoblandi: {p.name}")
    ctx.db.commit()
    return full(ctx, p)


@router.post("/periods/{pid}/adjustments", status_code=201)
def add_adjustment(pid: uuid.UUID, data: AdjustmentIn, ctx: Ctx = require("payroll.manage")) -> dict:
    p = draft(ctx, pid)
    e = get_owned(ctx, m.Employee, data.employee_id, "Xodim")
    ctx.db.add(m.PayrollAdjustment(org_id=ctx.org.id, period_id=p.id, created_by=ctx.user.id, **data.model_dump()))
    ctx.db.flush()
    svc.recalculate(ctx.db, p)
    audit.log(ctx, f"payroll.{data.kind}", "payroll_period", p.id, f"{e.full_name}: {'bonus' if data.kind == 'bonus' else 'ushlanma'} {exports.som(data.amount)} so‘m", {"sabab": data.reason})
    ctx.db.commit()
    return full(ctx, p)


@router.delete("/periods/{pid}/adjustments/{aid}")
def del_adjustment(pid: uuid.UUID, aid: uuid.UUID, ctx: Ctx = require("payroll.manage")) -> dict:
    p = draft(ctx, pid)
    a = get_owned(ctx, m.PayrollAdjustment, aid, "Tuzatma")
    if a.period_id != p.id:
        raise invalid("id", "Tuzatma bu davrga tegishli emas.")
    audit.log(ctx, "payroll.adjustment_delete", "payroll_period", p.id, f"{p.name}: {a.kind} o‘chirildi", {"summa": a.amount, "sabab": a.reason})
    ctx.db.delete(a)
    ctx.db.flush()
    svc.recalculate(ctx.db, p)
    ctx.db.commit()
    return full(ctx, p)


@router.post("/periods/{pid}/finalize")
def finalize(pid: uuid.UUID, data: FinalizeIn, ctx: Ctx = require("payroll.manage")) -> dict:
    p = draft(ctx, pid)
    if p.end_date > today():
        raise conflict("Davr hali tugamagan.", "period_open")
    svc.recalculate(ctx.db, p)
    if not p.records:
        raise conflict("Davrda hisoblanadigan tasdiqlangan davomat yo‘q.", "empty")
    if any(w["blocking"] for w in p.warnings):
        ctx.db.commit()
        raise AppError(409, "blocking_warnings", "Yakunlashdan oldin xatolarni bartaraf eting: " + " ".join(w["text"] for w in p.warnings if w["blocking"]))
    if p.warnings and not data.acknowledge_warnings:
        ctx.db.commit()
        raise AppError(409, "warnings", "Hisobga kirmagan yozuvlar bor. Ko‘rib chiqib tasdiqlang.")
    p.status, p.finalized_at, p.finalized_by = "finalized", now(), ctx.user.id
    entry = finance.post_payroll(ctx.db, ctx.org, p, ctx.user.id)   # demo: bitta bog'langan xarajat yozuvi
    if entry:
        audit.log(ctx, "finance.payroll", "finance_entry", entry.id, f"F-{entry.number}: {p.name} ish haqi xarajatga yozildi", {"summa": entry.amount, "davr": p.id})
    alerts.push(ctx.db, ctx.org, "payroll", "info", f"Ish haqi davri yakunlandi: {p.name}", f"{len(p.records)} xodim, yakunladi: {ctx.user.full_name}", f"/ish-haqi/{p.id}", "payroll.view", f"payroll-final:{p.id}")
    audit.log(ctx, "payroll.finalize", "payroll_period", p.id, f"Davr yakunlandi: {p.name}", {"jami": sum((r.total_amount for r in p.records), Decimal(0)), "ogohlantirishlar": p.warnings})
    ctx.db.commit()
    return full(ctx, p)


@router.delete("/periods/{pid}", status_code=204)
def delete(pid: uuid.UUID, ctx: Ctx = require("payroll.manage")) -> None:
    p = draft(ctx, pid)
    audit.log(ctx, "payroll.delete", "payroll_period", p.id, f"Qoralama davr o‘chirildi: {p.name}")
    ctx.db.delete(p)
    ctx.db.commit()


@router.get("/periods/{pid}/export.{ext}")
def export(pid: uuid.UUID, ext: Literal["xlsx", "pdf"], ctx: Ctx = require("payroll.view")) -> Response:
    p = get_owned(ctx, m.PayrollPeriod, pid, "Davr")
    data = exports.payroll_xlsx(ctx.org, p) if ext == "xlsx" else exports.payroll_pdf(ctx.org, p)
    mime = "application/pdf" if ext == "pdf" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    audit.log(ctx, "payroll.export", "payroll_period", p.id, f"Eksport ({ext}): {p.name}")
    ctx.db.commit()
    return Response(data, media_type=mime, headers={"Content-Disposition": f'attachment; filename="ish_haqi_{p.start_date}_{p.end_date}.{ext}"'})

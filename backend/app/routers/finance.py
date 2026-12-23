"""Moliyaviy tahlil (faqat demo tashkilot). Bank, to'lov, soliq yoki buxgalteriya tizimiga ulanmagan."""
import uuid
from datetime import date, timedelta
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, or_, select

from .. import audit, models as m
from ..audit import plain
from ..deps import Ctx, get_owned, require
from ..errors import conflict, invalid
from ..services import exports, finance as svc
from ..timeutil import fmt, now, today

router = APIRouter(prefix="/finance", tags=["Moliyaviy tahlil (demo)"])
Money = Annotated[Decimal, Field(gt=0, le=Decimal("100000000000"), decimal_places=2)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
Unit = Annotated[str | None, Query(max_length=40, description="bo'linma id, workshop, warehouse yoki none (taqsimlanmagan)")]
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def demo(*perms: str) -> Any:
    def dep(ctx: Ctx = require(*perms)) -> Ctx:
        svc.only_demo(ctx.org)
        return ctx
    return Depends(dep)


class UnitIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=150)]
    is_active: bool = True


class EntryIn(BaseModel):
    kind: Literal["income", "expense"]
    category: Annotated[str, StringConstraints(max_length=30)]
    unit_id: uuid.UUID | None = None
    amount: Money
    entry_date: date
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]


class EntryCreate(EntryIn):
    action: Literal["draft", "submit", "approve"] = "draft"


class ActIn(BaseModel):
    action: Literal["submit", "withdraw", "approve", "reject", "reverse"]
    note: Note | None = None
    version: int | None = None


class ExposureIn(BaseModel):
    quantity: Annotated[Decimal, Field(gt=0, le=Decimal("1000000"), decimal_places=3)]
    line_id: uuid.UUID | None = None
    unit_value: Money | None = None
    note: Note | None = None


class ProposalIn(BaseModel):
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]


# ---------- chiqish shakllari ----------
def unit_out(u: m.FinanceUnit) -> dict:
    return {"id": u.id, "kind": u.kind, "name": u.name, "warehouse_id": u.warehouse_id, "is_active": u.is_active}


def brief(e: m.FinanceEntry) -> dict:
    return {"id": e.id, "number": e.number, "code": f"F-{e.number:05d}", "kind": e.kind, "category": e.category, "category_label": svc.CATEGORY[e.category], "description": e.description, "amount": e.amount, "currency": e.currency,
            "entry_date": e.entry_date, "status": e.status, "origin": e.origin, "version": e.version, "created_at": e.created_at, "created_by": e.creator.full_name if e.creator else None, "decided_at": e.decided_at,
            "decided_by": e.decider.full_name if e.decider else None, "decision_note": e.decision_note, "event_id": e.event_id, "payroll_period_id": e.payroll_period_id, "document_id": e.document_id,
            "units": [{"id": x.unit_id, "name": x.unit.name if x.unit else None, "kind": x.unit.kind if x.unit else None, "amount": x.amount} for x in sorted(e.lines, key=lambda x: -x.amount)]}


def full(ctx: Ctx, e: m.FinanceEntry) -> dict:
    A = m.AuditLog
    log = ctx.db.scalars(select(A).where(A.org_id == ctx.org.id, A.entity_type == "finance_entry", A.entity_id == str(e.id)).order_by(A.id))
    can = ctx.can("finance.manage")
    acts = [k for k, (src, *_r) in svc.ACTIONS.items() if can and e.status == src and not (k == "reverse" and e.origin == "payroll") and not (k == "withdraw" and e.origin == "incident")]
    return plain({**brief(e), "basis": e.basis, "actions": acts, "editable": can and e.status == "draft" and e.origin == "manual", "can_open_event": ctx.can("events.view"),
                  "history": [{"action": x.action.removeprefix("finance."), "actor": x.actor, "at": x.created_at, "note": (x.changes or {}).get("izoh")} for x in log]})


def _period(d0: date | None, d1: date | None) -> tuple[date, date]:
    end = d1 or today()
    start = d0 or svc.shift_months(end.replace(day=1), -11)
    if start > end or (end - start).days > 366 * 3:
        raise invalid("date_to", "Sana oralig‘i noto‘g‘ri (ko‘pi bilan 3 yil).")
    return start, end


def _unit(ctx: Ctx, unit: str | None) -> str | uuid.UUID | None:
    if not unit or unit in ("none", "workshop", "warehouse"):
        return unit or None
    try:
        return get_owned(ctx, m.FinanceUnit, uuid.UUID(unit), "Bo‘linma").id
    except ValueError:
        raise invalid("unit", "Bo‘linma noto‘g‘ri.") from None


# ---------- bo'linmalar ----------
@router.get("/units", summary="Sexlar va omborlar (hisobot birliklari)")
def units(ctx: Ctx = require("employees.view")) -> list[dict]:
    U = m.FinanceUnit
    if not ctx.org.is_demo:   # modul yo'q tashkilotda ro'yxat bo'sh: xodim formasi ham shu yo'lni so'raydi
        return []
    return plain([unit_out(u) for u in ctx.db.scalars(select(U).where(U.org_id == ctx.org.id).order_by(U.kind.desc(), U.name))])


@router.post("/units", status_code=201, summary="Sex qo‘shish")
def add_unit(data: UnitIn, ctx: Ctx = demo("finance.manage")) -> dict:
    u = m.FinanceUnit(org_id=ctx.org.id, kind="workshop", **data.model_dump())
    ctx.db.add(u)
    ctx.db.flush()
    audit.log(ctx, "finance.unit_create", "finance_unit", u.id, f"Sex qo‘shildi: {u.name}")
    ctx.db.commit()
    return plain(unit_out(u))


@router.put("/units/{uid}", summary="Sex nomini yoki holatini o‘zgartirish")
def edit_unit(uid: uuid.UUID, data: UnitIn, ctx: Ctx = demo("finance.manage")) -> dict:
    u = get_owned(ctx, m.FinanceUnit, uid, "Bo‘linma")
    if u.kind == "warehouse":
        raise conflict("Ombor nomi va holati Sozlamalar bo‘limida o‘zgartiriladi.", "managed_elsewhere")
    diff = audit.apply(u, data.model_dump())
    audit.log(ctx, "finance.unit_update", "finance_unit", u.id, f"Sex yangilandi: {u.name}", diff)
    ctx.db.commit()
    return plain(unit_out(u))


# ---------- umumiy ko'rinish va foyda tahlili ----------
@router.get("/overview", summary="Tashkilot, sex yoki ombor bo‘yicha moliyaviy ko‘rinish")
def overview(ctx: Ctx = demo("finance.view"), date_from: date | None = None, date_to: date | None = None, unit: Unit = None) -> dict:
    db, org = ctx.db, ctx.org.id
    d0, d1 = _period(date_from, date_to)
    u = _unit(ctx, unit)
    p0, p1 = svc.previous(d0, d1)
    now_, before = svc.by_unit(db, org, d0, d1), svc.by_unit(db, org, p0, p1)
    zero = svc.pack((0, 0, 0, 0))
    # Qisqa davr tanlansa ham tendensiya ko'rinsin: kamida 12 oy
    t0 = min(d0.replace(day=1), svc.shift_months(d1.replace(day=1), -11))
    series = svc.monthly(db, org, t0, d1, u)
    xs, F = svc.open_exposures(db, org), m.FinanceEntry
    U = m.FinanceUnit
    recent = select(F).where(F.org_id == org, F.status != "draft").order_by(F.created_at.desc(), F.number.desc()).limit(8)
    return plain({
        "date_from": d0, "date_to": d1, "previous_from": p0, "previous_to": p1, "currency": "UZS", "totals": svc.totals(db, org, d0, d1, u), "previous": svc.totals(db, org, p0, p1, u), "comparable": svc.has_history(db, org, p0),
        "consolidated": svc.totals(db, org, d0, d1), "unallocated": now_.get(None, zero), "months": [{"month": mo, "in_range": mo >= d0.replace(day=1), **series.get(mo, zero)} for mo in svc.month_list(t0, d1)],
        "categories": svc.categories(db, org, d0, d1, u),
        "units": [{**unit_out(x), **now_.get(x.id, zero), "previous_net": before.get(x.id, zero)["net"]} for x in db.scalars(select(U).where(U.org_id == org).order_by(U.kind.desc(), U.name)) if x.is_active or x.id in now_],
        "pending": svc.waiting(db, org), "draft_payroll": svc.draft_payroll(db, org, d0, d1),
        "exposures": {"count": len(xs), "amount": sum((x.amount for x in xs), svc.ZERO), "items": [exposure_out(x) for x in xs[:6]]}, "recent": [brief(e) for e in db.scalars(recent)]})


@router.get("/profitability", summary="Sex va omborlar natijasi, davrlar taqqoslanadi")
def profitability(ctx: Ctx = demo("finance.view"), date_from: date | None = None, date_to: date | None = None, compare: Literal["previous", "year"] = "previous") -> dict:
    db, org = ctx.db, ctx.org.id
    d0, d1 = _period(date_from, date_to)
    p0, p1 = svc.previous(d0, d1) if compare == "previous" else (svc.shift_months(d0, -12), svc.shift_months(d1, -12))
    a, b, zero = svc.by_unit(db, org, d0, d1), svc.by_unit(db, org, p0, p1), svc.pack((0, 0, 0, 0))
    t0 = min(d0.replace(day=1), svc.shift_months(d1.replace(day=1), -11))
    split, mons, U = svc.monthly(db, org, t0, d1, None, split=True), svc.month_list(t0, d1), m.FinanceUnit
    row = lambda k: {"current": a.get(k, zero), "previous": b.get(k, zero), "months": [{"month": mo, "net": split.get((k, mo), zero)["net"]} for mo in mons]}  # noqa: E731
    return plain({"date_from": d0, "date_to": d1, "previous_from": p0, "previous_to": p1, "comparable": svc.has_history(db, org, p0),
                  "units": [{**unit_out(x), **row(x.id)} for x in db.scalars(select(U).where(U.org_id == org).order_by(U.kind.desc(), U.name)) if x.is_active or x.id in a or x.id in b],
                  "unallocated": row(None), "consolidated": {"current": svc.totals(db, org, d0, d1), "previous": svc.totals(db, org, p0, p1)}, "draft_payroll": svc.draft_payroll(db, org, d0, d1)})


# ---------- yozuvlar ----------
SORT = {"date": m.FinanceEntry.entry_date, "amount": m.FinanceEntry.amount, "number": m.FinanceEntry.number, "category": m.FinanceEntry.category, "status": m.FinanceEntry.status}


def _where(ctx: Ctx, kind, status, unit, category, origin, q, d0, d1) -> list:
    F, L, u = m.FinanceEntry, m.FinanceLine, _unit(ctx, unit)
    c = [F.org_id == ctx.org.id]
    c += [F.kind == kind] if kind else []
    c += [F.status.in_(status)] if status else []
    c += [F.category == category] if category else []
    c += [F.origin == origin] if origin else []
    c += [F.entry_date >= d0] if d0 else []
    c += [F.entry_date <= d1] if d1 else []
    if u:
        ids = select(m.FinanceUnit.id).where(m.FinanceUnit.org_id == ctx.org.id, m.FinanceUnit.kind == u) if u in ("workshop", "warehouse") else None
        c.append(select(L.id).where(L.entry_id == F.id, L.unit_id.is_(None) if u == "none" else L.unit_id.in_(ids) if ids is not None else L.unit_id == u).exists())
    if q:
        num = q.upper().removeprefix("F-").lstrip("0")
        c.append(or_(F.description.icontains(q, autoescape=True), F.number == int(num) if num.isdigit() and len(num) < 9 else F.description == q))
    return c


@router.get("/entries", summary="Daromad va xarajat yozuvlari")
def entries(ctx: Ctx = demo("finance.view"), kind: Literal["income", "expense"] | None = None, status: Annotated[list[Literal["draft", "pending", "approved", "rejected", "reversed"]] | None, Query()] = None, unit: Unit = None,
            category: Annotated[str | None, Query(max_length=30)] = None, origin: Annotated[str | None, Query(max_length=20)] = None, q: Annotated[str | None, Query(max_length=80)] = None, date_from: date | None = None, date_to: date | None = None,
            sort: Literal["date", "amount", "number", "category", "status"] = "date", order: Literal["asc", "desc"] = "desc", page: Annotated[int, Query(ge=1, le=10_000)] = 1) -> dict:
    F = m.FinanceEntry
    base = _where(ctx, kind, None, unit, category, origin, q, date_from, date_to)
    cond = [*base, F.status.in_(status)] if status else base
    col = SORT[sort]
    rows = ctx.db.scalars(select(F).where(*cond).order_by(col.asc() if order == "asc" else col.desc(), F.number.desc()).offset((page - 1) * 25).limit(25))
    n, amount = ctx.db.execute(select(func.count(), func.coalesce(func.sum(F.amount), 0)).where(*cond)).one()
    counts = {s: {"count": c, "amount": a} for s, c, a in ctx.db.execute(select(F.status, func.count(), func.sum(F.amount)).where(*base).group_by(F.status))}
    cats = [{"category": c, "label": svc.CATEGORY[c], "amount": a, "count": k} for c, a, k in ctx.db.execute(select(F.category, func.sum(F.amount), func.count()).where(*base, F.status == "approved").group_by(F.category).order_by(func.sum(F.amount).desc()))]
    return plain({"total": n, "page": page, "page_size": 25, "amount": amount, "counts": counts, "categories": cats, "items": [brief(e) for e in rows]})


def _check(ctx: Ctx, data: EntryIn) -> None:
    svc.check_category(data.kind, data.category)
    if data.category in svc.RESERVED:
        raise invalid("category", svc.RESERVED[data.category])
    if data.entry_date > today() or data.entry_date < today() - timedelta(days=366 * 5):
        raise invalid("entry_date", "Sana bugundan keyin yoki 5 yildan eski bo‘lmasin.")
    if data.unit_id and not get_owned(ctx, m.FinanceUnit, data.unit_id, "Bo‘linma").is_active:
        raise invalid("unit_id", "Bu bo‘linma nofaol.")


def _step(ctx: Ctx, e: m.FinanceEntry, action: str, note: str | None = None, version: int | None = None) -> None:
    verb = svc.act(ctx.db, ctx.org, e, action, user=ctx.user, note=note, version=version)
    audit.log(ctx, f"finance.{action}", "finance_entry", e.id, f"F-{e.number} {verb}: {svc.CATEGORY[e.category]}, {svc.som(e.amount)} so‘m", {"holat": e.status, "izoh": note})


@router.post("/entries", status_code=201, summary="Namunaviy yozuv qo‘shish")
def add_entry(data: EntryCreate, ctx: Ctx = demo("finance.manage")) -> dict:
    _check(ctx, data)
    e = svc.create(ctx.db, ctx.org, **data.model_dump(exclude={"unit_id", "action"}), parts=[(data.unit_id, data.amount)], user_id=ctx.user.id)
    audit.log(ctx, "finance.create", "finance_entry", e.id, f"F-{e.number} yaratildi: {svc.CATEGORY[e.category]}, {svc.som(e.amount)} so‘m")
    for step in {"draft": (), "submit": ("submit",), "approve": ("submit", "approve")}[data.action]:
        _step(ctx, e, step)
    ctx.db.commit()
    ctx.db.refresh(e)
    return full(ctx, e)


@router.get("/entries/{fid}", summary="Yozuv, uning asosi va tarixi")
def get_entry(fid: uuid.UUID, ctx: Ctx = demo("finance.view")) -> dict:
    return full(ctx, get_owned(ctx, m.FinanceEntry, fid, "Moliyaviy yozuv"))


def _draft(ctx: Ctx, fid: uuid.UUID) -> m.FinanceEntry:
    e = get_owned(ctx, m.FinanceEntry, fid, "Moliyaviy yozuv", lock=True)
    if e.status != "draft" or e.origin != "manual":
        raise conflict("Faqat qo‘lda kiritilgan qoralama o‘zgartiriladi. Tasdiqlangan yozuv storno qilinadi.", "not_draft")
    return e


@router.put("/entries/{fid}", summary="Qoralamani tahrirlash")
def edit_entry(fid: uuid.UUID, data: EntryIn, ctx: Ctx = demo("finance.manage")) -> dict:
    e = _draft(ctx, fid)
    _check(ctx, data)
    if data.kind != e.kind:
        raise invalid("kind", "Yozuv turini o‘zgartirib bo‘lmaydi.")
    diff = audit.apply(e, data.model_dump(exclude={"unit_id", "kind"}))
    if [x.unit_id for x in e.lines] != [data.unit_id] or "amount" in diff:
        e.lines[:] = [m.FinanceLine(org_id=ctx.org.id, unit_id=data.unit_id, amount=data.amount)]
    e.version += 1
    audit.log(ctx, "finance.update", "finance_entry", e.id, f"F-{e.number} tahrirlandi", diff)
    ctx.db.commit()
    ctx.db.refresh(e)
    return full(ctx, e)


@router.delete("/entries/{fid}", status_code=204, summary="Qoralamani o‘chirish (tasdiqlangan yozuv o‘chirilmaydi)")
def delete_entry(fid: uuid.UUID, ctx: Ctx = demo("finance.manage")) -> None:
    e = _draft(ctx, fid)
    audit.log(ctx, "finance.delete", "finance_entry", e.id, f"F-{e.number} qoralama o‘chirildi: {e.description}", {"summa": e.amount})
    ctx.db.delete(e)
    ctx.db.commit()


@router.post("/entries/{fid}/action", summary="Yuborish, tasdiqlash, rad etish yoki storno")
def entry_action(fid: uuid.UUID, data: ActIn, ctx: Ctx = demo("finance.manage")) -> dict:
    e = get_owned(ctx, m.FinanceEntry, fid, "Moliyaviy yozuv", lock=True)
    if e.event_id:
        get_owned(ctx, m.Event, e.event_id, "Hodisa", lock=True)   # tasdiqlash paytida hodisa qayta ochilib qolmasin
    _step(ctx, e, data.action, data.note, data.version)
    ctx.db.commit()
    ctx.db.refresh(e)
    return full(ctx, e)


# ---------- hodisaning moliyaviy ta'siri ----------
def exposure_out(x: m.LossExposure) -> dict:
    return {"id": x.id, "event_id": x.event_id, "event_number": x.event.number, "event_title": x.event.title, "event_status": x.event.status, "occurred_at": x.event.occurred_at, "document_id": x.document_id, "document": x.document.number if x.document else None,
            "product": x.product, "quantity": x.quantity, "unit_value": x.unit_value, "amount": x.amount, "source": x.source, "note": x.note, "created_by": x.creator.full_name if x.creator else None, "created_at": x.created_at}


def impact(ctx: Ctx, ev: m.Event) -> dict:
    F, X = m.FinanceEntry, m.LossExposure
    x = ctx.db.scalars(select(X).where(X.event_id == ev.id)).first()
    rows = list(ctx.db.scalars(select(F).where(F.org_id == ctx.org.id, F.event_id == ev.id).order_by(F.number.desc())))
    live = next((e for e in rows if e.status in ("pending", "approved")), None)
    ok = svc.reconciliation.applicable(ev)
    return plain({"applicable": ok, "exposure": exposure_out(x) if x else None, "suggestion": svc.suggest(ctx.db, ev) if ok and not x else None, "documents": svc.related_lines(ctx.db, ev) if ok else [],
                  "can_estimate": ok and live is None and ev.status in svc.OPEN_EVENT, "blocked": svc.block_reason(ev, x, live), "can_open_entry": ctx.can("finance.view"),
                  # menejer faqat o'z hodisasi bo'yicha taklif holatini ko'radi, moliya yozuvlarini emas
                  "proposals": [{"id": e.id, "code": f"F-{e.number:05d}", "status": e.status, "amount": e.amount, "created_at": e.created_at, "created_by": e.creator.full_name if e.creator else None, "note": e.basis.get("note"),
                                 "decided_at": e.decided_at, "decided_by": e.decider.full_name if e.decider else None, "decision_note": e.decision_note} for e in rows]})


@router.get("/incidents/{eid}", summary="Hodisaning ehtimoliy moliyaviy ta’siri")
def incident(eid: uuid.UUID, ctx: Ctx = demo("events.view", "finance.propose")) -> dict:
    return impact(ctx, get_owned(ctx, m.Event, eid, "Hodisa"))


@router.put("/incidents/{eid}/exposure", summary="Ehtimoliy xavfni baholash (xarajat emas)")
def put_exposure(eid: uuid.UUID, data: ExposureIn, ctx: Ctx = demo("events.review", "finance.propose")) -> dict:
    ev = get_owned(ctx, m.Event, eid, "Hodisa", lock=True)
    x = svc.set_exposure(ctx.db, ctx.org, ev, **data.model_dump(), user_id=ctx.user.id)
    audit.log(ctx, "finance.exposure", "event", ev.id, f"№{ev.number}: ehtimoliy xavf {svc.som(x.amount)} so‘m deb baholandi", {"miqdor": x.quantity, "birlik qiymati": x.unit_value, "manba": x.source, "izoh": x.note})
    ctx.db.commit()
    return impact(ctx, ev)


@router.delete("/incidents/{eid}/exposure", summary="Bahoni bekor qilish")
def del_exposure(eid: uuid.UUID, ctx: Ctx = demo("events.review", "finance.propose")) -> dict:
    ev = get_owned(ctx, m.Event, eid, "Hodisa", lock=True)
    x = ctx.db.scalars(select(m.LossExposure).where(m.LossExposure.event_id == ev.id, m.LossExposure.org_id == ctx.org.id)).first()
    if x is None or svc.live_entry(ctx.db, ev):
        raise conflict("Baho yo‘q yoki u bo‘yicha taklif yuborilgan.", "proposed")
    audit.log(ctx, "finance.exposure_delete", "event", ev.id, f"№{ev.number}: ehtimoliy xavf bahosi olib tashlandi", {"summa": x.amount})
    ctx.db.delete(x)
    ctx.db.commit()
    return impact(ctx, ev)


@router.post("/incidents/{eid}/proposal", status_code=201, summary="Moliyaviy tuzatish taklifi (tasdiqlanmaguncha hisobga kirmaydi)")
def add_proposal(eid: uuid.UUID, data: ProposalIn, ctx: Ctx = demo("events.review", "finance.propose")) -> dict:
    ev = get_owned(ctx, m.Event, eid, "Hodisa", lock=True)
    e = svc.propose(ctx.db, ctx.org, ev, note=data.note, user=ctx.user)
    audit.log(ctx, "finance.propose", "finance_entry", e.id, f"F-{e.number}: №{ev.number} hodisa bo‘yicha taklif, {svc.som(e.amount)} so‘m", {"holat": "pending", "izoh": data.note, "hodisa": ev.number})
    ctx.db.commit()
    return impact(ctx, ev)


# ---------- eksport ----------
@router.get("/export/entries.xlsx", summary="Yozuvlar, Excel")
def entries_xlsx(ctx: Ctx = demo("finance.view"), kind: Literal["income", "expense"] | None = None, unit: Unit = None, date_from: date | None = None, date_to: date | None = None) -> Response:
    F, (d0, d1) = m.FinanceEntry, _period(date_from, date_to)
    rows = [[f"F-{e.number:05d}", e.entry_date.strftime("%d.%m.%Y"), "Daromad" if e.kind == "income" else "Xarajat", svc.CATEGORY[e.category], e.description, ", ".join(x.unit.name if x.unit else "Taqsimlanmagan" for x in e.lines), e.amount, svc.STATUS[e.status],
             svc.ORIGIN[e.origin], e.creator.full_name if e.creator else "", e.decider.full_name if e.decider else "", e.decision_note or ""]
            for e in ctx.db.scalars(select(F).where(*_where(ctx, kind, None, unit, None, None, None, d0, d1)).order_by(F.entry_date, F.number).limit(20_000))]
    data = exports.table_xlsx("DEMO: daromad va xarajat yozuvlari", [ctx.org.name, f"{d0:%d.%m.%Y} – {d1:%d.%m.%Y}. Hisobga faqat “Tasdiqlangan” yozuvlar kiradi.", f"Tuzildi: {fmt(now())}"],
                              ["Yozuv", "Sana", "Turi", "Turkum", "Izoh", "Bo‘linma", "Summa, so‘m", "Holat", "Manba", "Kiritdi", "Qaror qildi", "Qaror izohi"], rows, [11, 12, 11, 26, 44, 28, 18, 18, 18, 22, 22, 36], {7})
    return _file(ctx, data, f"moliya_yozuvlar_{d0}_{d1}", "Moliyaviy yozuvlar eksporti")


@router.get("/export/profitability.xlsx", summary="Bo‘linmalar natijasi, Excel")
def profitability_xlsx(ctx: Ctx = demo("finance.view"), date_from: date | None = None, date_to: date | None = None) -> Response:
    d0, d1 = _period(date_from, date_to)
    a, U = svc.by_unit(ctx.db, ctx.org.id, d0, d1), m.FinanceUnit
    line = lambda name, kind, x: [name, kind, x["revenue"], x["operating"], x["payroll"], x["losses"], x["expenses"], x["net"]]  # noqa: E731
    zero = svc.pack((0, 0, 0, 0))
    rows = [line(u.name, "Sex" if u.kind == "workshop" else "Ombor", a.get(u.id, zero)) for u in ctx.db.scalars(select(U).where(U.org_id == ctx.org.id).order_by(U.kind.desc(), U.name))] + [line("Taqsimlanmagan", "Umumiy", a.get(None, zero))]
    data = exports.table_xlsx("DEMO: sex va omborlar natijasi", [ctx.org.name, f"{d0:%d.%m.%Y} – {d1:%d.%m.%Y}. Soddalashtirilgan operatsion natija, auditdan o‘tgan sof foyda emas."],
                              ["Bo‘linma", "Turi", "Daromad", "Operatsion xarajat", "Ish haqi", "Inventar zarari", "Jami xarajat", "Natija"], rows, [30, 12, 18, 20, 18, 18, 18, 18], {3, 4, 5, 6, 7, 8}, line("JAMI", "", svc.totals(ctx.db, ctx.org.id, d0, d1)))
    return _file(ctx, data, f"bolinmalar_natijasi_{d0}_{d1}", "Bo‘linmalar natijasi eksporti")


def _file(ctx: Ctx, data: bytes, name: str, summary: str) -> Response:
    audit.log(ctx, "finance.export", "organization", ctx.org.id, summary)
    ctx.db.commit()
    return Response(data, media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})

import uuid
from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import case, func, or_, select

from .. import audit, models as m
from ..audit import plain
from ..deps import Ctx, get_owned, require
from ..errors import AppError, invalid
from ..listing import Order, Sort, ordered
from ..orgsettings import org_settings
from ..services import attendance, demo_media, events, notifications, reconciliation, storage
from ..timeutil import day_bounds, now

router = APIRouter(prefix="/events", tags=["Hodisalar"])
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


class StatusIn(BaseModel):
    status: Literal["under_review", "confirmed", "false_positive", "resolved"]
    note: Note | None = None
    confirmed_kind: Literal["inventory_discrepancy", "security_breach", "other"] | None = None
    version: int


class NoteIn(BaseModel):
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class AssignIn(BaseModel):
    user_id: uuid.UUID | None


class DocumentIn(BaseModel):
    document_id: uuid.UUID | None
    note: Note | None = None


def brief(e: m.Event) -> dict:
    return {"id": e.id, "number": e.number, "title": e.title, "description": e.description, "category": e.category, "severity": e.severity,
            "status": e.status, "is_incident": e.is_incident, "camera": e.camera_label, "camera_id": e.camera_id, "zone": e.zone,
            "warehouse": e.warehouse.name if e.warehouse else None, "occurred_at": e.occurred_at, "recon_status": e.recon_status,
            "assignee": e.assignee.full_name if e.assignee else None, "is_demo": e.source == "demo",
            "evidence": sorted({x.kind for x in e.evidence if not x.purged_at} | ({"video"} if e.media_key else set())), "source": e.source, "is_simulated": e.is_simulated, "object_type": e.object_type,
            "track_id": e.track_id, "media": demo_media.still(e.media_key, float(e.media_at), e.track_id) if e.media_key else None, "detections": e.detections}


def full(ctx: Ctx, e: m.Event) -> dict:
    db = ctx.db
    duty = attendance.on_duty(db, ctx.org.id, e.warehouse_id, e.occurred_at) if e.warehouse_id and ctx.can("attendance.view") else []
    hist = db.scalars(select(m.EventHistory).where(m.EventHistory.event_id == e.id, m.EventHistory.org_id == ctx.org.id).order_by(m.EventHistory.id))
    notes = db.scalars(select(m.Notification).where(m.Notification.event_id == e.id, m.Notification.org_id == ctx.org.id, m.Notification.kind != "update").order_by(m.Notification.created_at))
    doc = e.document
    return plain({
        **brief(e), "received_at": e.received_at, "rule_hits": e.rule_hits, "version": e.version, "confirmed_kind": e.confirmed_kind,
        "ai_confidence": float(e.ai_confidence) if e.ai_confidence is not None else None, "ai_model": e.ai_model, "person_count": e.person_count,
        "direction": e.direction, "object_count": e.object_count, "product_code": e.product_code, "assigned_to": e.assigned_to,
        "zone_rule": {"id": z.id, "name": z.name, "polygon": z.polygon, "objects": z.objects, "severity": z.severity} if (z := db.get(m.CameraZone, e.zone_id) if e.zone_id else None) else None,
        "employee": {"id": e.employee.id, "name": e.employee.full_name} if e.employee else None,
        "recon": {"status": e.recon_status, "at": e.recon_at, **(e.recon_details or {})},
        "document": {"id": doc.id, "number": doc.number, "doc_type": doc.doc_type, "doc_date": doc.doc_date} if doc and ctx.can("documents.view") else None,
        "evidence_items": [{"id": x.id, "kind": x.kind, "mime": x.mime, "size": x.size, "sha256": x.sha256, "is_demo": x.is_demo, "duration": x.duration, "purged": bool(x.purged_at)}
                           for x in e.evidence] if ctx.can("evidence.view") else [],
        "evidence_restricted": bool(e.evidence) and not ctx.can("evidence.view"),
        "on_duty": [{"employee_id": a.employee_id, "name": a.employee.full_name, "position": a.employee.position, "check_in_at": a.check_in_at,
                     "check_out_at": a.check_out_at, "verification": a.verification} for a in duty],
        "transitions": sorted(events.TRANSITIONS[e.status]) if ctx.can("events.review") else [],
        "history": [{"id": h.id, "action": h.action, "from": h.from_status, "to": h.to_status, "note": h.note, "channel": h.channel,
                     "user": h.user.full_name if h.user else None, "at": h.created_at} for h in hist],
        "notifications": [{"id": n.id, "recipient": n.recipient.display_name if n.recipient else "O‘chirilgan", "status": n.status, "attempts": n.attempts,
                           "delivered_at": n.delivered_at, "last_error": n.last_error} for n in notes],
    })


_level = case((m.Event.severity == "critical", 3), (m.Event.severity == "warning", 2), else_=1)
SORT = {"number": m.Event.number, "time": m.Event.occurred_at, "status": m.Event.status, "severity": _level, "recon": m.Event.recon_status}


@router.get("")
def list_events(ctx: Ctx = require("events.view"), scope: Literal["incidents", "all"] = "incidents", page: Annotated[int, Query(ge=1, le=10_000)] = 1,
                status: Annotated[list[str] | None, Query()] = None, severity: Literal["info", "warning", "critical"] | None = None,
                camera_id: uuid.UUID | None = None, warehouse_id: uuid.UUID | None = None, recon: str | None = None, category: str | None = None, mine: bool = False,
                date_from: date | None = None, date_to: date | None = None, q: Annotated[str | None, Query(max_length=80)] = None, sort: Sort = None, order: Order = "desc") -> dict:
    E = m.Event
    cond = [E.org_id == ctx.org.id]
    if scope == "incidents":
        cond.append(E.is_incident)
    counts_cond = list(cond)
    if status:
        cond.append(E.status.in_(status))
    for col, v in ((E.severity, severity), (E.camera_id, camera_id), (E.warehouse_id, warehouse_id), (E.recon_status, recon), (E.category, category)):
        if v:
            cond.append(col == v)
    if mine:
        cond.append(E.assigned_to == ctx.user.id)
    if date_from:
        cond.append(E.occurred_at >= day_bounds(date_from)[0])
    if date_to:
        cond.append(E.occurred_at < day_bounds(date_to)[1])
    if q:
        n = q.strip().lstrip("#")
        ors = [E.title.icontains(q, autoescape=True), E.description.icontains(q, autoescape=True), E.camera_label.icontains(q, autoescape=True)]
        if n.isdigit() and len(n) < 10:
            ors.append(E.number == int(n))
        cond.append(or_(*ors))
    total = ctx.db.scalar(select(func.count()).select_from(E).where(*cond))
    rows = ctx.db.scalars(select(E).where(*cond).order_by(*ordered(SORT, sort, order, E.occurred_at.desc(), E.number.desc())).offset((page - 1) * 25).limit(25))
    counts = dict(ctx.db.execute(select(E.status, func.count()).where(*counts_cond).group_by(E.status)).tuples().all())
    return {"total": total, "page": page, "page_size": 25, "counts": counts, "items": plain([brief(e) for e in rows])}


@router.get("/{eid}")
def get_event(eid: uuid.UUID, ctx: Ctx = require("events.view")) -> dict:
    return full(ctx, get_owned(ctx, m.Event, eid, "Hodisa"))


@router.post("/{eid}/status")
def set_status(eid: uuid.UUID, data: StatusIn, ctx: Ctx = require("events.review")) -> dict:
    e = get_owned(ctx, m.Event, eid, "Hodisa", lock=True)
    old = events.transition(ctx.db, e, data.status, user_id=ctx.user.id, note=data.note, kind=data.confirmed_kind, channel="web", version=data.version)
    audit.log(ctx, "event.status", "event", e.id, f"Hodisa #{e.number}: {notifications.STATUS_LABEL[old]} → {notifications.STATUS_LABEL[e.status]}",
              {"status": {"eski": old, "yangi": e.status}, "turi": e.confirmed_kind, "izoh": data.note})
    ctx.db.commit()
    return full(ctx, e)


@router.post("/{eid}/notes")
def add_note(eid: uuid.UUID, data: NoteIn, ctx: Ctx = require("events.review")) -> dict:
    e = get_owned(ctx, m.Event, eid, "Hodisa")
    events.add_history(ctx.db, e, "note", user_id=ctx.user.id, note=data.note, channel="web")
    audit.log(ctx, "event.note", "event", e.id, f"Hodisa #{e.number}: izoh qo‘shildi")
    ctx.db.commit()
    return full(ctx, e)


@router.post("/{eid}/assign")
def assign(eid: uuid.UUID, data: AssignIn, ctx: Ctx = require("events.review")) -> dict:
    e = get_owned(ctx, m.Event, eid, "Hodisa", lock=True)
    name = "Belgilanmagan"
    if data.user_id:
        mem = ctx.db.scalars(select(m.Membership).where(m.Membership.org_id == ctx.org.id, m.Membership.user_id == data.user_id, m.Membership.is_active,
                                                        m.Membership.role.in_(["owner", "director", "manager"]))).first()
        if mem is None:
            raise invalid("user_id", "Bu foydalanuvchini mas’ul qilib bo‘lmaydi.")
        name = mem.user.full_name
    diff = audit.apply(e, {"assigned_to": data.user_id})
    if diff:
        e.version += 1
        events.add_history(ctx.db, e, "assigned", user_id=ctx.user.id, note=name, channel="web")
        audit.log(ctx, "event.assign", "event", e.id, f"Hodisa #{e.number}: mas’ul — {name}", diff)
    ctx.db.commit()
    ctx.db.refresh(e)
    return full(ctx, e)


@router.post("/{eid}/recheck")
def recheck(eid: uuid.UUID, ctx: Ctx = require("events.review", "documents.view")) -> dict:
    """1C hujjatlarini qayta solishtiradi. Hodisa holatini o'zgartirmaydi."""
    e = get_owned(ctx, m.Event, eid, "Hodisa", lock=True)
    old = e.recon_status
    res = reconciliation.reconcile(ctx.db, e, org_settings(ctx.org).recon_window_minutes)
    events.add_history(ctx.db, e, "recheck", user_id=ctx.user.id, note=res.summary if res else "Bu turdagi hodisa solishtirilmaydi", channel="web")
    notifications.queue_updates(ctx.db, e)
    audit.log(ctx, "event.recheck", "event", e.id, f"Hodisa #{e.number}: hujjatlar qayta tekshirildi", {"natija": {"eski": old, "yangi": e.recon_status}})
    ctx.db.commit()
    return full(ctx, e)


@router.post("/{eid}/document")
def link_document(eid: uuid.UUID, data: DocumentIn, ctx: Ctx = require("events.review", "documents.view")) -> dict:
    """Menejer hujjatni qo'lda biriktiradi (yoki uzadi)."""
    e = get_owned(ctx, m.Event, eid, "Hodisa", lock=True)
    doc = get_owned(ctx, m.InventoryDocument, data.document_id, "Hujjat") if data.document_id else None
    if doc and doc.status != "posted":
        raise invalid("document_id", "Faqat o‘tkazilgan hujjatni biriktirish mumkin.")
    diff = audit.apply(e, {"document_id": doc.id if doc else None})
    e.version += 1
    label = f"№{doc.number}" if doc else "uzildi"
    events.add_history(ctx.db, e, "document", user_id=ctx.user.id, note=" — ".join(x for x in (f"Hujjat {label}", data.note) if x), channel="web")
    audit.log(ctx, "event.document", "event", e.id, f"Hodisa #{e.number}: hujjat {label}", diff)
    ctx.db.commit()
    ctx.db.refresh(e)
    return full(ctx, e)


@router.get("/{eid}/evidence/{vid}")
def evidence(eid: uuid.UUID, vid: uuid.UUID, request: Request, ctx: Ctx = require("evidence.view")) -> FileResponse:
    x = get_owned(ctx, m.EventEvidence, vid, "Dalil")
    if x.event_id != eid or x.purged_at:
        raise AppError(404, "not_found", "Dalil topilmadi yoki saqlash muddati tugagan.")
    path = storage.resolve(x.path)
    A = m.AuditLog
    recent = ctx.db.scalar(select(A.id).where(A.org_id == ctx.org.id, A.user_id == ctx.user.id, A.action == "evidence.view", A.entity_id == str(x.id),
                                              A.created_at > now() - timedelta(minutes=10)).limit(1))
    if not recent:
        audit.log(ctx, "evidence.view", "evidence", x.id, "Dalil ochildi")
        ctx.db.commit()
    return FileResponse(path, media_type=x.mime, headers={"Cache-Control": "private, no-store", "Content-Disposition": "inline"})

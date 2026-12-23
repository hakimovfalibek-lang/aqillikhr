"""Jonli monitoring, bildirishnomalar, video arxiv, 1C solishtirish va hisobotlar."""
import uuid
from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, select
from sqlalchemy.dialects.postgresql import insert

from .. import audit, models as m
from ..audit import plain
from ..deps import Ctx, require
from ..errors import invalid
from ..services import alerts, attendance, events, exports, monitoring, notifications as nt, video
from ..timeutil import day_bounds, fmt, now, today

router = APIRouter()
DOCS = {"incoming": "Kirim", "outgoing": "Chiqim"}


@router.get("/monitoring", tags=["Jonli monitoring"])
def overview(ctx: Ctx = require("cameras.view", "events.view")) -> dict:
    return plain(monitoring.build(ctx))


# ---------- Bildirishnomalar markazi ----------
class ReadIn(BaseModel):
    ids: list[int] = Field(default=[], max_length=200)
    all: bool = False


@router.get("/alerts", tags=["Bildirishnomalar"])
def list_alerts(ctx: Ctx = require(), kind: str | None = None, severity: str | None = None, unread: bool = False, page: Annotated[int, Query(ge=1, le=10_000)] = 1) -> dict:
    A, R, perms = m.Alert, m.AlertRead, ctx.perms
    cond = [*alerts.visible(ctx.org.id, perms)]
    cond += [A.kind == kind] if kind else []
    cond += [A.severity == severity] if severity else []
    cond += [R.alert_id.is_(None)] if unread else []
    q = select(A, R.read_at).outerjoin(R, and_(R.alert_id == A.id, R.user_id == ctx.user.id)).where(*cond)
    total = ctx.db.scalar(select(func.count()).select_from(q.subquery()))
    rows = ctx.db.execute(q.order_by(A.created_at.desc(), A.id.desc()).offset((page - 1) * 30).limit(30))
    return plain({"total": total, "page": page, "page_size": 30, "unread": alerts.unread(ctx.db, ctx.org.id, ctx.user.id, perms), "kinds": alerts.KINDS, "items": [
        {**{k: getattr(a, k) for k in ("id", "kind", "severity", "title", "body", "link", "event_id", "is_demo", "created_at")}, "read": bool(r)} for a, r in rows]})


@router.post("/alerts/read", tags=["Bildirishnomalar"])
def mark_read(data: ReadIn, ctx: Ctx = require()) -> dict:
    A, perms = m.Alert, ctx.perms
    q = select(A.id).where(*alerts.visible(ctx.org.id, perms))
    ids = list(ctx.db.scalars(q if data.all else q.where(A.id.in_(data.ids))))
    if ids:
        ctx.db.execute(insert(m.AlertRead).values([{"alert_id": i, "user_id": ctx.user.id} for i in ids]).on_conflict_do_nothing())
        ctx.db.commit()
    return {"unread": alerts.unread(ctx.db, ctx.org.id, ctx.user.id, perms)}


# ---------- Video arxiv ----------
def files(e: m.Event) -> list[dict]:
    """Yuklab olinadigan fayllar. Demo hodisada fayl demo videodan kesib olinadi (id yo'q, hajmi oldindan noma'lum)."""
    out = [{"id": x.id, "kind": x.kind, "size": x.size, "duration": x.duration, "mime": x.mime} for x in e.evidence if not x.purged_at]
    return out or ([{"id": None, "kind": "video", "size": None, "duration": round(min(float(e.media_at), 4.0) + 6.0, 1), "mime": "video/mp4"}] if e.media_key else [])


@router.get("/archive", tags=["Video arxiv"])
def archive(ctx: Ctx = require("events.view", "evidence.view"), camera_id: uuid.UUID | None = None, category: str | None = None, date_from: date | None = None, date_to: date | None = None,
            kind: Literal["all", "video", "image"] = "all", page: Annotated[int, Query(ge=1, le=10_000)] = 1) -> dict:
    """Dalili saqlanib turgan hodisalar: rasm, klip yoki demo videodagi lahza."""
    E, X = m.Event, m.EventEvidence
    alive = select(X.id).where(X.event_id == E.id, X.purged_at.is_(None))
    has = alive.exists() | E.media_key.is_not(None) if kind == "all" else alive.where(X.kind == kind).exists() | (E.media_key.is_not(None) if kind == "video" else False)
    cond = [E.org_id == ctx.org.id, has]
    cond += [E.camera_id == camera_id] if camera_id else []
    cond += [E.category == category] if category else []
    cond += [E.occurred_at >= day_bounds(date_from)[0]] if date_from else []
    cond += [E.occurred_at < day_bounds(date_to)[1]] if date_to else []
    total = ctx.db.scalar(select(func.count()).select_from(E).where(*cond))
    rows = ctx.db.scalars(select(E).where(*cond).order_by(E.occurred_at.desc()).offset((page - 1) * 24).limit(24))
    return plain({"total": total, "page": page, "page_size": 24, "items": [
        {**monitoring.event_card(e), "files": files(e)} for e in rows], "mp4": video.ffmpeg() is not None})


# ---------- 1C solishtirish ----------
def _recon_events(ctx: Ctx, d0: date, d1: date, status: str | None):
    E = m.Event
    q = select(E).where(E.org_id == ctx.org.id, E.category == "goods_movement", E.occurred_at >= day_bounds(d0)[0], E.occurred_at < day_bounds(d1)[1])
    return q.where(E.recon_status == status) if status else q


@router.get("/reconciliation", tags=["1C solishtirish"])
def reconciliation(ctx: Ctx = require("events.view", "documents.view"), date_from: date | None = None, date_to: date | None = None, status: str | None = None,
                   page: Annotated[int, Query(ge=1, le=10_000)] = 1) -> dict:
    d1 = date_to or today()
    d0 = date_from or d1 - timedelta(days=30)
    if d0 > d1:
        raise invalid("date_to", "Sana oralig‘i noto‘g‘ri.")
    E, D = m.Event, m.InventoryDocument
    every = _recon_events(ctx, d0, d1, None).subquery()
    q = _recon_events(ctx, d0, d1, status)
    rows = list(ctx.db.scalars(q.order_by(E.occurred_at.desc()).offset((page - 1) * 25).limit(25)))
    counts = dict(ctx.db.execute(select(every.c.recon_status, func.count()).group_by(every.c.recon_status)).tuples().all())
    # Hech bir hodisaga mos kelmagan hujjatlar: hujjat bor, harakat ko'rinmagan
    used = {c["document_id"] for e in ctx.db.scalars(_recon_events(ctx, d0, d1, None)) for c in (e.recon_details or {}).get("candidates", [])[:1]} | {
        str(x) for x in ctx.db.scalars(select(E.document_id).where(E.org_id == ctx.org.id, E.document_id.is_not(None)))}
    docs = [d for d in ctx.db.scalars(select(D).where(D.org_id == ctx.org.id, D.status == "posted", D.doc_date >= day_bounds(d0)[0], D.doc_date < day_bounds(d1)[1]).order_by(D.doc_date.desc())) if str(d.id) not in used]
    src = ctx.db.scalars(select(m.Integration).where(m.Integration.org_id == ctx.org.id, m.Integration.kind == "onec")).first()
    last = ctx.db.scalar(select(func.max(m.DocumentImport.created_at)).where(m.DocumentImport.org_id == ctx.org.id))
    source = "demo" if ctx.org.is_demo else "connected" if src and src.ok else "error" if src and src.last_error else "file" if last else "not_configured"
    return plain({"total": ctx.db.scalar(select(func.count()).select_from(q.subquery())), "page": page, "page_size": 25, "counts": counts, "source": source, "last_import_at": last, "date_from": d0, "date_to": d1,
                  "items": [{**monitoring.event_card(e), "recon_status": e.recon_status, "summary": (e.recon_details or {}).get("summary"), "missing": (e.recon_details or {}).get("missing", []),
                             "candidate": next(iter((e.recon_details or {}).get("candidates", [])), None), "quantity": e.object_count, "product_code": e.product_code, "direction": e.direction,
                             "employee": e.employee.full_name if e.employee else None} for e in rows],
                  "unmatched_documents": [{"id": d.id, "number": d.number, "doc_type": d.doc_type, "doc_date": d.doc_date, "quantity": sum(x.quantity for x in d.lines), "product": d.lines[0].product_name if d.lines else None,
                                           "responsible": d.employee.full_name if d.employee else d.responsible_name} for d in docs[:20]], "unmatched_total": len(docs)})


# ---------- Ombor ko'rinishi ----------
@router.get("/warehouses/overview", tags=["Tashkilot"])
def warehouses_overview(ctx: Ctx = require("documents.view")) -> list[dict]:
    db, org, (d0, d1) = ctx.db, ctx.org.id, day_bounds(today())
    E, D, C, A = m.Event, m.InventoryDocument, m.Camera, m.AttendanceRecord
    out = []
    for w in db.scalars(select(m.Warehouse).where(m.Warehouse.org_id == org).order_by(m.Warehouse.name)):
        n = lambda model, *c: db.scalar(select(func.count()).select_from(model).where(model.org_id == org, model.warehouse_id == w.id, *c))  # noqa: E731, B023
        docs = dict(db.execute(select(D.doc_type, func.count()).where(D.org_id == org, D.warehouse_id == w.id, D.status == "posted", D.doc_date >= d1 - timedelta(days=7), D.doc_date < d1).group_by(D.doc_type)).tuples().all())
        out.append({"id": w.id, "code": w.code, "name": w.name, "address": w.address, "work_start": w.work_start, "work_end": w.work_end, "is_active": w.is_active,
                    "open_now": events.in_working_hours(w, now()), "documents_7d": {"incoming": docs.get("incoming", 0), "outgoing": docs.get("outgoing", 0)},
                    "cameras": n(C, C.is_active) if ctx.can("cameras.view") else None,
                    "present": len({a.employee_id for a in attendance.on_duty(db, org, w.id, now())}) if ctx.can("attendance.view") else None,
                    "events_today": n(E, E.occurred_at >= d0, E.occurred_at < d1) if ctx.can("events.view") else None,
                    "open_incidents": n(E, E.is_incident, E.status.in_(events.OPEN_STATUSES)) if ctx.can("events.view") else None,
                    "zones": [{"camera": c.name, "camera_id": c.id, "zone": c.zone, "zone_type": c.zone_type, "restricted": [z.name for z in c.zones if z.is_active]}
                              for c in db.scalars(select(C).where(C.org_id == org, C.warehouse_id == w.id).order_by(C.code))] if ctx.can("cameras.view") else []})
    return plain(out)


# ---------- Hisobotlar ----------
def _range(d0: date | None, d1: date | None) -> tuple[date, date]:
    end = d1 or today()
    start = d0 or end - timedelta(days=30)
    if start > end or (end - start).days > 366:
        raise invalid("date_to", "Sana oralig‘i noto‘g‘ri (ko‘pi bilan 1 yil).")
    return start, end


def _xlsx(ctx: Ctx, title: str, slug: str, d0: date, d1: date, head: list[str], rows: list[list], widths: list[int]) -> Response:
    data = exports.table_xlsx(title, [f"{ctx.org.name}{' — DEMO MA’LUMOTLAR' if ctx.org.is_demo else ''}", f"{d0:%d.%m.%Y} – {d1:%d.%m.%Y}"], head, rows, widths)
    audit.log(ctx, f"report.{slug}", "report", None, f"Hisobot eksport qilindi: {title} ({len(rows)} qator)")
    ctx.db.commit()
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="{slug}_{d0}_{d1}.xlsx"'})


@router.get("/reports/events.xlsx", tags=["Hisobotlar"])
def report_events(ctx: Ctx = require("events.view"), date_from: date | None = None, date_to: date | None = None, scope: Literal["all", "incidents"] = "all") -> Response:
    d0, d1 = _range(date_from, date_to)
    E = m.Event
    q = select(E).where(E.org_id == ctx.org.id, E.occurred_at >= day_bounds(d0)[0], E.occurred_at < day_bounds(d1)[1])
    q = q.where(E.is_incident) if scope == "incidents" else q
    sev = {"critical": "Kritik", "warning": "Diqqat", "info": "Ma’lumot"}
    rows = [[e.number, fmt(e.occurred_at, "%d.%m.%Y %H:%M:%S"), e.camera_label, e.zone or "", events.CATEGORIES[e.category], e.title, sev[e.severity], events.OBJECTS.get(e.object_type or "", ""),
             float(e.ai_confidence) if e.ai_confidence is not None else "", nt.STATUS_LABEL[e.status], e.assignee.full_name if e.assignee else "", nt.RECON_LABEL[e.recon_status],
             "Simulyatsiya" if e.is_simulated else "Demo video" if e.source == "demo" else "Tizim" if e.source == "system" else "Kamera"]
            for e in ctx.db.scalars(q.order_by(E.occurred_at.desc()).limit(20000))]
    return _xlsx(ctx, "Hodisalar hisoboti" if scope == "incidents" else "Kamera hodisalari hisoboti", "hodisalar" if scope == "incidents" else "kamera_hodisalari", d0, d1,
                 ["№", "Vaqti", "Kamera", "Zona", "Turi", "Nomi", "Muhimlik", "Obyekt", "Model ishonchi", "Holat", "Mas’ul", "1C hujjat", "Manba"], rows, [8, 20, 18, 22, 24, 30, 11, 18, 14, 14, 22, 22, 14])


@router.get("/reports/reconciliation.xlsx", tags=["Hisobotlar"])
def report_recon(ctx: Ctx = require("events.view", "documents.view"), date_from: date | None = None, date_to: date | None = None) -> Response:
    d0, d1 = _range(date_from, date_to)
    rows = []
    for e in ctx.db.scalars(_recon_events(ctx, d0, d1, None).order_by(m.Event.occurred_at.desc()).limit(20000)):
        c = next(iter((e.recon_details or {}).get("candidates", [])), None) or {}
        rows.append([e.number, fmt(e.occurred_at, "%d.%m.%Y %H:%M"), e.camera_label, DOCS.get(e.direction or "", ""), e.product_code or "", float(e.object_count) if e.object_count is not None else "",
                     nt.RECON_LABEL[e.recon_status], c.get("number", ""), float(c["quantity"]) if c.get("quantity") else "", c.get("responsible") or "", nt.STATUS_LABEL[e.status]])
    return _xlsx(ctx, "1C solishtirish hisoboti", "1c_solishtirish", d0, d1, ["Hodisa №", "Vaqti", "Kamera", "Yo‘nalish", "Mahsulot kodi", "Kuzatilgan miqdor", "Natija", "Hujjat №", "Hujjatdagi miqdor", "Mas’ul", "Qaror"],
                 rows, [10, 18, 18, 11, 16, 18, 24, 12, 18, 24, 14])

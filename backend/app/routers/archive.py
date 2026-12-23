"""Video arxivdan yuklab olish. Har so'rovda ruxsat tekshiriladi va kim, qachon, nimani olgani auditga yoziladi.

Aqillik HR uzluksiz yozuv saqlamaydi: arxivda faqat hodisaga biriktirilgan rasm va kliplar bor. Vaqt oralig'i bo'yicha yuklash ham shu fayllarni ZIP qilib beradi.
"""
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from starlette.background import BackgroundTask

from .. import audit, models as m
from ..deps import Ctx, get_owned, require
from ..errors import AppError, invalid
from ..security import limiter
from ..services import demo_media, storage, video
from ..timeutil import aware, fmt, now

router = APIRouter(prefix="/archive", tags=["Video arxiv"])
MAX_FILES, MAX_BYTES, MAX_SPAN = 500, 2 * 1024**3, timedelta(days=31)
BEFORE, AFTER = 4.0, 6.0        # demo klip: hodisadan oldingi va keyingi soniyalar (haqiqiy kamera klipi bilan bir xil)
Fmt = Annotated[Literal["original", "mp4"], Query(description="mp4: WebM klip MP4 ga o‘tkaziladi. Serverda ffmpeg bo‘lmasa, asl fayl beriladi")]


def _send(path: Path, name: str, mime: str, temp: bool = False) -> StreamingResponse:
    return StreamingResponse(storage.stream(path), media_type=mime, background=BackgroundTask(path.unlink, missing_ok=True) if temp else None,
                             headers={"Content-Disposition": f'attachment; filename="{name}"', "Content-Length": str(path.stat().st_size), "Cache-Control": "private, no-store"})


def _log(ctx: Ctx, kind: str, eid, what: str, **changes) -> None:
    audit.log(ctx, "evidence.download", kind, eid, what, changes)
    ctx.db.commit()


def _span(ctx: Ctx, camera_id: uuid.UUID, start: datetime, end: datetime, kind: str):
    """Shu kameraning shu oraliqdagi saqlanib turgan fayllari."""
    get_owned(ctx, m.Camera, camera_id, "Kamera")
    a, b = aware(start), aware(end)
    if b <= a or b - a > MAX_SPAN or a > now():
        raise invalid("end", "Oraliq 1 daqiqadan 31 kungacha bo‘lsin va tugashi boshlanishidan keyin kelsin.")
    X, E = m.EventEvidence, m.Event
    q = select(X, E).join(E, E.id == X.event_id).where(X.org_id == ctx.org.id, E.camera_id == camera_id, E.occurred_at >= a, E.occurred_at < b, X.purged_at.is_(None))
    return q if kind == "all" else q.where(X.kind == kind)


@router.get("/range", summary="Oraliqda nechta fayl bor va hajmi qancha")
def span_info(camera_id: uuid.UUID, start: datetime, end: datetime, ctx: Ctx = require("events.view", "evidence.view"), kind: Literal["all", "video", "image"] = "all") -> dict:
    q = _span(ctx, camera_id, start, end, kind).subquery()
    n, size = ctx.db.execute(select(func.count(), func.coalesce(func.sum(q.c.size), 0))).one()
    return {"files": n, "size": int(size), "allowed": 0 < n <= MAX_FILES and size <= MAX_BYTES, "max_files": MAX_FILES, "max_bytes": MAX_BYTES}


@router.get("/range/download", response_class=StreamingResponse, summary="Vaqt oralig‘idagi hamma rasm va kliplar, ZIP")
def span_download(camera_id: uuid.UUID, start: datetime, end: datetime, ctx: Ctx = require("events.view", "evidence.view"), kind: Literal["all", "video", "image"] = "all") -> StreamingResponse:
    rows = ctx.db.execute(_span(ctx, camera_id, start, end, kind).order_by(m.Event.occurred_at, m.EventEvidence.kind).limit(MAX_FILES + 1)).all()
    if not rows:
        raise AppError(404, "not_found", "Bu oraliqda saqlangan fayl yo‘q.")
    total = sum(x.size for x, _ in rows)
    if len(rows) > MAX_FILES or total > MAX_BYTES:
        raise invalid("end", f"Fayllar juda ko‘p: bir martada ko‘pi bilan {MAX_FILES} ta va 2 GB. Oraliqni qisqartiring.")
    limiter.check(f"zip:{ctx.user.id}", 6)
    files = [(f"{e.number:05d}_{storage.file_name(e.camera_label, None, e.occurred_at, Path(x.path).suffix)}", path) for x, e in rows if (path := (storage.root() / x.path).resolve()).is_relative_to(storage.root())]
    e = rows[0][1]
    name = storage.file_name(e.camera_label, e.camera.code if e.camera else None, aware(start), "") + f"_{fmt(aware(end), '%Y-%m-%d_%H-%M')}.zip"
    _log(ctx, "camera", camera_id, f"{e.camera_label}: arxivdan {len(rows)} ta fayl yuklab olindi", boshi=aware(start), oxiri=aware(end), hajm=total)
    return StreamingResponse(storage.stream_zip(files), media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "private, no-store"})


# /range yo'llari /{vid} dan oldin turadi
@router.get("/{vid}/download", response_class=StreamingResponse, summary="Bitta rasm yoki klipni yuklab olish")
def download(vid: uuid.UUID, ctx: Ctx = require("events.view", "evidence.view"), format: Fmt = "original") -> StreamingResponse:
    x = get_owned(ctx, m.EventEvidence, vid, "Dalil")
    if x.purged_at:
        raise AppError(404, "not_found", "Dalil topilmadi yoki saqlash muddati tugagan.")
    e, src = ctx.db.get(m.Event, x.event_id), storage.resolve(x.path)
    convert = format == "mp4" and x.kind == "video" and x.mime != "video/mp4"
    if convert:
        limiter.check(f"mp4:{ctx.user.id}", 20)
    name, mime, number = storage.file_name(e.camera_label, e.camera.code if e.camera else None, e.occurred_at, src.suffix), x.mime, e.number
    _log(ctx, "evidence", x.id, f"Hodisa #{number}: fayl yuklab olindi", fayl=name, hajm=x.size, format=format)
    if convert and (out := video.to_mp4(src)):
        return _send(out, name.rsplit(".", 1)[0] + ".mp4", "video/mp4", temp=True)
    return _send(src, name, mime)


@router.get("/events/{eid}/download", response_class=StreamingResponse, summary="Hodisaning klipi (bo‘lmasa rasmi). Demo hodisada demo videodan kesib olinadi")
def download_event(eid: uuid.UUID, ctx: Ctx = require("events.view", "evidence.view"), format: Fmt = "original") -> StreamingResponse:
    e = get_owned(ctx, m.Event, eid, "Hodisa")
    files = sorted((x for x in e.evidence if not x.purged_at), key=lambda x: x.kind != "video")
    if files:
        return download(files[0].id, ctx, format)
    if not e.media_key:
        raise AppError(404, "not_found", "Dalil topilmadi yoki saqlash muddati tugagan.")
    limiter.check(f"mp4:{ctx.user.id}", 20)
    src, at = demo_media.ROOT / e.media_key / "video.webm", float(e.media_at)
    name = "DEMO_" + storage.file_name(e.camera_label, e.camera.code if e.camera else None, e.occurred_at, ".mp4")
    _log(ctx, "event", e.id, f"Hodisa #{e.number}: fayl yuklab olindi", fayl=name, demo=True)
    out = video.cut(src, at - BEFORE, min(at, BEFORE) + AFTER)
    return _send(out, name, "video/mp4", temp=True) if out else _send(src, name[:-4] + ".webm", "video/webm")

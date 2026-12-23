import uuid
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field, StringConstraints, field_validator
from sqlalchemy import func, select

from .. import audit, models as m
from ..audit import plain
from ..config import get_settings
from ..deps import Ctx, get_owned, require
from ..errors import conflict, not_found
from ..services import demo_media, live, storage
from ..services.dashboard import camera_mode, camera_state
from .org import Code

router = APIRouter(prefix="/cameras", tags=["Kameralar"])


class CameraIn(BaseModel):
    code: Code
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
    warehouse_id: uuid.UUID | None = None
    zone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None = None
    zone_type: Literal["storage", "loading", "entrance", "restricted"] = "storage"
    is_active: bool = True
    detect_person: bool = True
    detect_vehicle: bool = True
    min_confidence: Annotated[Decimal, Field(ge=Decimal("0.35"), le=Decimal("0.95"), decimal_places=2)] = Decimal("0.70")


Unit = Annotated[float, Field(ge=0, le=1)]


class ZoneIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    polygon: Annotated[list[tuple[Unit, Unit]], Field(min_length=3, max_length=16)]
    objects: Annotated[list[Literal["person", "vehicle"]], Field(min_length=1, max_length=2)]
    direction: Literal["enter", "exit", "both"] = "enter"
    schedule: Literal["always", "after_hours"] = "always"
    severity: Literal["warning", "critical"] = "critical"
    cooldown_seconds: int = Field(default=30, ge=5, le=3600)
    is_active: bool = True

    @field_validator("polygon")
    @classmethod
    def _area(cls, v):
        area = abs(sum(v[i - 1][0] * v[i][1] - v[i][0] * v[i - 1][1] for i in range(len(v)))) / 2
        if area < 0.002:
            raise ValueError("Zona juda kichik")
        return [(round(x, 4), round(y, 4)) for x, y in v]

    @field_validator("objects")
    @classmethod
    def _uniq(cls, v):
        return sorted(set(v))


def zone_out(z: m.CameraZone) -> dict:
    return {k: getattr(z, k) for k in ("id", "name", "polygon", "objects", "direction", "schedule", "severity", "cooldown_seconds", "is_active")}


def out(c: m.Camera, last=None, count: int = 0) -> dict:
    state = camera_state(c)
    return plain({
        "id": c.id, "code": c.code, "name": c.name, "zone": c.zone, "zone_type": c.zone_type, "is_active": c.is_active,
        "warehouse_id": c.warehouse_id, "warehouse": c.warehouse.name if c.warehouse else None, "state": state,
        "last_heartbeat_at": c.last_heartbeat_at, "last_frame_at": c.last_frame_at,
        # FPS faqat hozir onlayn va qurilma o'lchagan bo'lsa
        "measured_fps": float(c.reported_fps) if state == "online" and c.reported_fps is not None else None,
        "last_error": c.last_error, "last_error_at": c.last_error_at,
        "snapshot_at": c.snapshot_at if c.snapshot_path else None, "last_event_at": last, "event_count": count,
        "online_window_seconds": get_settings().camera_online_seconds,
        "source": c.source, "mode": camera_mode(c, state), "detect_person": c.detect_person, "detect_vehicle": c.detect_vehicle, "min_confidence": float(c.min_confidence),
        "vision": c.vision, "last_inference_at": c.last_inference_at, "zones": [zone_out(z) for z in c.zones],
        "media": {"key": c.demo_media, "duration": demo_media.tracks(c.demo_media)["duration"], "model": demo_media.tracks(c.demo_media)["model"]} if c.demo_media else None,
    })


@router.get("")
def list_cameras(ctx: Ctx = require("cameras.view")) -> list[dict]:
    E = m.Event
    stats = {cid: (last, n) for cid, last, n in ctx.db.execute(
        select(E.camera_id, func.max(E.occurred_at), func.count()).where(E.org_id == ctx.org.id).group_by(E.camera_id))}
    return [out(c, *stats.get(c.id, (None, 0))) for c in
            ctx.db.scalars(select(m.Camera).where(m.Camera.org_id == ctx.org.id).order_by(m.Camera.is_active.desc(), m.Camera.code))]


@router.post("", status_code=201)
def create(data: CameraIn, ctx: Ctx = require("cameras.manage")) -> dict:
    if data.warehouse_id:
        get_owned(ctx, m.Warehouse, data.warehouse_id, "Ombor")
    if ctx.org.is_demo:
        raise conflict("Demo tashkilotga haqiqiy kamera qo‘shilmaydi: demo va real yozuvlar aralashmasligi kerak.", "demo_org")
    c = m.Camera(org_id=ctx.org.id, **data.model_dump())
    ctx.db.add(c)
    ctx.db.flush()
    audit.log(ctx, "camera.create", "camera", c.id, f"Kamera ro‘yxatga olindi: {c.name}")
    ctx.db.commit()
    return out(c)


@router.put("/{cid}")
def update(cid: uuid.UUID, data: CameraIn, ctx: Ctx = require("cameras.manage")) -> dict:
    c = get_owned(ctx, m.Camera, cid, "Kamera")
    if data.warehouse_id:
        get_owned(ctx, m.Warehouse, data.warehouse_id, "Ombor")
    diff = audit.apply(c, data.model_dump())
    audit.log(ctx, "camera.update", "camera", c.id, f"Kamera yangilandi: {c.name}", diff)
    ctx.db.commit()
    ctx.db.refresh(c)
    return out(c)


@router.delete("/{cid}", status_code=204)
def delete(cid: uuid.UUID, ctx: Ctx = require("cameras.manage")) -> None:
    c = get_owned(ctx, m.Camera, cid, "Kamera")
    if ctx.db.scalar(select(m.Event.id).where(m.Event.camera_id == c.id).limit(1)):
        raise conflict("Bu kamerada hodisalar bor. O‘chirish o‘rniga nofaol qiling.", "has_events")
    storage.remove(c.snapshot_path)
    audit.log(ctx, "camera.delete", "camera", c.id, f"Kamera o‘chirildi: {c.name}")
    ctx.db.delete(c)
    ctx.db.commit()


@router.get("/{cid}/snapshot")
def snapshot(cid: uuid.UUID, ctx: Ctx = require("evidence.view")) -> FileResponse:
    c = get_owned(ctx, m.Camera, cid, "Kamera")
    if not c.snapshot_path:
        raise not_found("Kadr")
    return FileResponse(storage.resolve(c.snapshot_path), media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})


@router.get("/{cid}/stream", summary="Jonli oqim: kadr va qutilar bitta paketda")
def stream(cid: uuid.UUID, ctx: Ctx = require("evidence.view")) -> StreamingResponse:
    c = get_owned(ctx, m.Camera, cid, "Kamera")
    if c.source == "demo":
        raise conflict("Demo kamera jonli oqim bermaydi.", "demo_source")
    live.watch(c.id)
    return StreamingResponse(live.stream(c.id), media_type="application/octet-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@router.post("/{cid}/zones", status_code=201)
def create_zone(cid: uuid.UUID, data: ZoneIn, ctx: Ctx = require("cameras.manage")) -> dict:
    c = get_owned(ctx, m.Camera, cid, "Kamera")
    if len(c.zones) >= 12:
        raise conflict("Bitta kamerada ko‘pi bilan 12 ta zona bo‘ladi.")
    z = m.CameraZone(org_id=ctx.org.id, camera_id=c.id, **data.model_dump())
    ctx.db.add(z)
    ctx.db.flush()
    audit.log(ctx, "zone.create", "zone", z.id, f"{c.name}: “{z.name}” zonasi qo‘shildi")
    ctx.db.commit()
    return plain(zone_out(z))


@router.put("/{cid}/zones/{zid}")
def update_zone(cid: uuid.UUID, zid: uuid.UUID, data: ZoneIn, ctx: Ctx = require("cameras.manage")) -> dict:
    z = get_owned(ctx, m.CameraZone, zid, "Zona")
    if z.camera_id != cid:
        raise not_found("Zona")
    diff = audit.apply(z, {**data.model_dump(), "polygon": [list(p) for p in data.polygon]})
    audit.log(ctx, "zone.update", "zone", z.id, f"“{z.name}” zonasi yangilandi", diff)
    ctx.db.commit()
    return plain(zone_out(z))


@router.delete("/{cid}/zones/{zid}", status_code=204)
def delete_zone(cid: uuid.UUID, zid: uuid.UUID, ctx: Ctx = require("cameras.manage")) -> None:
    z = get_owned(ctx, m.CameraZone, zid, "Zona")
    if z.camera_id != cid:
        raise not_found("Zona")
    audit.log(ctx, "zone.delete", "zone", z.id, f"“{z.name}” zonasi o‘chirildi")
    ctx.db.delete(z)
    ctx.db.commit()

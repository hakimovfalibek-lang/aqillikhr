"""Qurilma (kamera/bot) → server. X-API-Key, scope=ingest.

Maydon nomlari mavjud kamera.py/bot.py shartnomasi bilan bir xil: kamera, matn, rasm.
Qolganlari ixtiyoriy kengaytma.
"""
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, Header, UploadFile
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError
from sqlalchemy import select

from .. import models as m
from ..config import get_settings
from ..deps import DeviceCtx, device
from ..errors import AppError, invalid, not_found
from ..security import sha256
from ..services import events, live, notifications, storage, video as clips, watchdog
from ..timeutil import aware, now

router = APIRouter(prefix="/ingest", tags=["Qurilmalar (kamera va bot)"])
Dev = Annotated[DeviceCtx, Depends(device("ingest"))]
LiveDev = Annotated[DeviceCtx, Depends(device("ingest", ":live", 3000))]   # ~5 kamera × 10 kadr/s
Unit = Annotated[float, Field(ge=-0.5, le=1.5)]


class Box(BaseModel):
    """Kadrdagi bitta obyekt. Koordinatalar kadrga nisbatan 0..1."""
    model_config = ConfigDict(extra="ignore")
    track: int | None = Field(default=None, ge=0, le=10**9)
    label: Literal["person", "bicycle", "car", "motorcycle", "bus", "truck"]
    confidence: float | None = Field(default=None, ge=0, le=1)
    box: tuple[Unit, Unit, Unit, Unit]


class LiveMeta(BaseModel):
    model_config = ConfigDict(extra="ignore")
    t: float
    boxes: list[Box] = Field(default=[], max_length=200)
    fps: float | None = Field(default=None, ge=0, le=1000)
    inference_ms: float | None = Field(default=None, ge=0, le=1e6)
    model: str | None = Field(default=None, max_length=80)
    classes: list[str] = Field(default=[], max_length=100)
    width: int | None = Field(default=None, ge=1, le=20000)
    height: int | None = Field(default=None, ge=1, le=20000)
    source: str | None = Field(default=None, max_length=200)


_boxes = TypeAdapter(Annotated[list[Box], Field(max_length=50)])
_dt = TypeAdapter(datetime)


def _parse(raw: str | None) -> datetime | None:
    try:
        return aware(_dt.validate_python(raw)) if raw else None
    except (ValidationError, OverflowError):
        return None


def _skew(device_now: str | None, t: datetime) -> tuple[timedelta, str]:
    """Qurilma soati server soatidan qancha farq qiladi. 2 daqiqagacha farq e'tiborga olinmaydi."""
    dev = _parse(device_now)
    if dev is None or abs(t - dev) <= timedelta(minutes=2):
        return timedelta(0), ""
    n = round(abs(t - dev).total_seconds() / 60)
    return t - dev, f"Kamera kompyuteri soati {f'{n // 1440} kun' if n >= 2880 else f'{n // 60} soat {n % 60} daqiqa' if n >= 60 else f'{n} daqiqa'} {'orqada' if t > dev else 'oldinda'}"


def _when(raw: str | None, device_now: str | None) -> tuple[datetime, dict | None]:
    """Hodisa vaqti va izoh. Soati noto'g'ri kameraning hodisasi rad etilmaydi: vaqt tuzatiladi yoki server vaqti olinadi."""
    t = now()
    if not raw:
        return t, None
    at, (skew, text), hit = _parse(raw), _skew(device_now, t), None
    if at is not None and skew:
        try:
            at += skew
            hit = {"rule": "clock_fixed", "severity": "info", "text": text + ". Hodisa vaqti server soati bo‘yicha tuzatildi"}
        except OverflowError:
            at = None
    if at is None or not t - timedelta(days=30) <= at <= t + timedelta(minutes=5):
        return t, {"rule": "clock_unknown", "severity": "warning", "text": f"Vaqti shubhali: kamera “{raw[:40]}” deb yubordi. Server qabul qilgan vaqt yozildi"}
    return at, hit


def _evidence(file: UploadFile | None, max_mb: int, field: str, sniff) -> tuple[bytes | None, tuple[str, str] | None, str]:
    """Yaroqsiz fayl hodisani bekor qilmaydi: hodisa fayl biriktirilmasdan yoziladi va sababi tarixda qoladi."""
    if file is None:
        return None, None, ""
    try:
        data = storage.read_limited(file.file, max_mb, field)
        return data, sniff(data), ""
    except AppError as exc:
        return None, None, exc.message


def _dec(raw: str | None, name: str, lo: Decimal, hi: Decimal) -> Decimal | None:
    if raw in (None, ""):
        return None
    try:
        v = Decimal(raw)
    except InvalidOperation:
        v = Decimal("NaN")
    if not v.is_finite() or not lo <= v <= hi:
        raise invalid(name, f"{name} {lo}–{hi} oralig‘ida son bo‘lishi kerak.")
    return v


@router.post("/events", status_code=201, summary="Hodisani qabul qilish (idempotent)")
def ingest_event(
    dev: Dev,
    kamera: Annotated[str, Form(min_length=1, max_length=80, description="Kamera kodi yoki nomi")],
    matn: Annotated[str, Form(min_length=1, max_length=500)],
    rasm: Annotated[UploadFile | None, File()] = None,
    video: Annotated[UploadFile | None, File()] = None,
    vaqt: Annotated[str | None, Form(max_length=100, description="Hodisa vaqti, qurilma soati bo‘yicha")] = None,
    qurilma_vaqti: Annotated[str | None, Form(max_length=100, description="So‘rov yuborilayotgan paytdagi qurilma soati. Soat farqi shundan aniqlanadi")] = None,
    turi: Annotated[Literal["person_appeared", "person_left", "goods_movement", "camera_error", "vehicle_detected", "zone_breach", "other"] | None, Form()] = None,
    obyekt: Annotated[Literal["person", "bicycle", "car", "motorcycle", "bus", "truck"] | None, Form(description="Model qaytargan sinf")] = None,
    trek: Annotated[int | None, Form(ge=0, le=2_000_000_000, description="Kuzatuv raqami")] = None,
    zona_id: Annotated[str | None, Form(max_length=40)] = None,
    qutilar: Annotated[str | None, Form(max_length=20_000, description="JSON: [{track,label,confidence,box:[x,y,w,h]}], 0..1")] = None,
    ishonch: Annotated[str | None, Form(max_length=20, description="Model qaytargan haqiqiy ishonch, 0..1")] = None,
    model: Annotated[str | None, Form(max_length=80)] = None,
    yonalish: Annotated[Literal["incoming", "outgoing"] | None, Form()] = None,
    miqdor: Annotated[str | None, Form(max_length=20)] = None,
    mahsulot_kodi: Annotated[str | None, Form(max_length=80)] = None,
    xodim_kodi: Annotated[str | None, Form(max_length=40)] = None,
    yuborilgan: Annotated[bool, Form(description="Bot zaxira rejimida Telegramga o‘zi yuborgan")] = False,
    idempotency_key: Annotated[str | None, Header(max_length=100)] = None,
) -> dict:
    cfg = get_settings()
    img, img_t, img_err = _evidence(rasm, cfg.max_image_mb, "rasm", storage.sniff_image)
    vid, vid_t, vid_err = _evidence(video, cfg.max_video_mb, "video", storage.sniff_video)
    at, clock = _when(vaqt, qurilma_vaqti)
    try:
        boxes = [b.model_dump(mode="json") for b in _boxes.validate_json(qutilar)] if qutilar else []
        zone = m.uuid.UUID(zona_id) if zona_id else None
    except (ValidationError, ValueError):
        boxes, zone = [], None   # qo'shimcha ma'lumot buzuq bo'lsa ham hodisaning o'zi yoziladi
    conf = _dec(ishonch, "ishonch", Decimal(0), Decimal(1))
    if conf is not None and not model:
        raise invalid("model", "Ishonch yuborilsa, model nomi ham ko‘rsatilishi kerak.")
    # Kalit bo'lmasa: aynan bir xil kadr qayta kelganda takrorlanmasin. Kadr ham bo'lmasa — alohida hodisa.
    key = idempotency_key or (f"sha:{sha256(f'{kamera}|{matn}|'.encode() + img)}" if img else f"srv:{now().timestamp()}:{sha256(kamera + matn)[:16]}")
    ev, dup, queued = events.ingest(
        dev.db, dev.org, camera_ref=kamera.strip(), text=matn.strip(), occurred_at=at, clock=clock, key=key, source="camera", category=turi,
        ai_confidence=conf, ai_model=model, direction=yonalish, object_count=_dec(miqdor, "miqdor", Decimal("0.001"), Decimal("1e9")),
        product_code=mahsulot_kodi, employee_code=xodim_kodi, already_notified=yuborilgan,
        object_type=obyekt, track_id=trek, zone_id=zone, detections=boxes)
    if not dup:
        for name, reason in (("Rasm", img_err), ("Video", vid_err)):
            if reason:
                events.add_history(dev.db, ev, "evidence_rejected", note=f"{name} biriktirilmadi: {reason}")
        saved = []
        try:
            for kind, data, t in (("image", img, img_t), ("video", vid, vid_t)):
                if data:
                    st = storage.save(dev.org.id, data, *t)
                    saved.append(st.path)
                    dev.db.add(m.EventEvidence(org_id=dev.org.id, event_id=ev.id, kind=kind, path=st.path, mime=st.mime, size=st.size, sha256=st.sha256))
            dev.db.commit()
        except Exception:
            for p in saved:
                storage.remove(p)
            raise
    else:
        dev.db.commit()
    return {"id": ev.id, "raqam": ev.number, "dublikat": dup, "muhimlik": ev.severity, "navbatga": queued, "ogohlantirish": [x for x in (clock and clock["text"], img_err, vid_err) if x]}


@router.post("/events/{event_id}/video", status_code=201, summary="Hodisaga keyinroq tayyor bo‘lgan klipni biriktirish")
def attach_video(event_id: str, dev: Dev, video: Annotated[UploadFile, File()]) -> dict:
    try:
        ev = dev.db.scalars(select(m.Event).where(m.Event.org_id == dev.org.id, m.Event.id == TypeAdapter(m.uuid.UUID).validate_python(event_id))).first()
    except ValidationError:
        ev = None
    if ev is None:
        raise not_found("Hodisa")
    data = storage.read_limited(video.file, get_settings().max_video_mb, "video")
    t = storage.sniff_video(data)
    V = m.EventEvidence
    if dev.db.scalar(select(V.id).where(V.event_id == ev.id, V.sha256 == sha256(data))):
        return {"dublikat": True}
    if dev.db.scalar(select(V.id).where(V.event_id == ev.id, V.kind == "video")):
        raise AppError(409, "video_exists", "Bu hodisada video allaqachon bor.")
    st = storage.save(dev.org.id, data, *t)
    dev.db.add(V(org_id=dev.org.id, event_id=ev.id, kind="video", path=st.path, mime=st.mime, size=st.size, sha256=st.sha256, duration=clips.duration(storage.resolve(st.path))))
    events.add_history(dev.db, ev, "video_attached")
    notifications.queue_clip(dev.db, ev)
    dev.db.commit()
    return {"dublikat": False}


@router.post("/heartbeat", summary="Kameraning haqiqiy holati")
def heartbeat(
    dev: Dev,
    kamera: Annotated[str, Form(min_length=1, max_length=80)],
    ishlayapti: Annotated[bool, Form(description="Oxirgi kadr o‘qildimi")],
    fps: Annotated[str | None, Form(max_length=20, description="Qurilma o‘lchagan qayta ishlash tezligi")] = None,
    xato: Annotated[str | None, Form(max_length=300)] = None,
    qurilma_vaqti: Annotated[str | None, Form(max_length=100, description="Qurilma soati")] = None,
    kadr: Annotated[UploadFile | None, File(description="So‘nggi kadr (JPEG)")] = None,
) -> dict:
    cam, t = _camera(dev, kamera), now()
    if ishlayapti:
        watchdog.recovered(dev.db, cam, t)
    cam.last_heartbeat_at, cam.capture_ok = t, ishlayapti
    cam.reported_fps = _dec(fps, "fps", Decimal(0), Decimal(1000)) if ishlayapti else None
    if ishlayapti:
        cam.last_frame_at = t
    else:
        cam.last_error, cam.last_error_at = xato or "Kamera kadr bermayapti", t
    if ishlayapti and (text := _skew(qurilma_vaqti, t)[1]):
        cam.last_error, cam.last_error_at = text + ". Soatni to‘g‘rilang", t
    if kadr is not None and ishlayapti:
        data = storage.read_limited(kadr.file, 1, "kadr")
        mime, ext = storage.sniff_image(data)
        if mime != "image/jpeg":
            raise AppError(415, "bad_image", "Kadr JPEG bo‘lishi kerak.")
        old = cam.snapshot_path
        cam.snapshot_path, cam.snapshot_at = storage.save(dev.org.id, data, mime, ext, "snapshots").path, t
        dev.db.commit()
        storage.remove(old)
    dev.db.commit()
    return {"ok": True, "keyingi_soniya": min(30, get_settings().camera_online_seconds // 3)}


def _camera(dev: DeviceCtx, ref: str) -> m.Camera:
    C, ref = m.Camera, ref.strip()
    cam = (dev.db.scalars(select(C).where(C.org_id == dev.org.id, C.code == ref)).first()
           or dev.db.scalars(select(C).where(C.org_id == dev.org.id, C.name == ref)).first())
    if cam is None:
        raise AppError(404, "unknown_camera", "Kamera saytda ro‘yxatdan o‘tmagan. Kod yoki nomini tekshiring.")
    return cam


@router.get("/config", summary="Kamera dasturi uchun sozlama: zonalar, sinflar, ishonch chegarasi")
def config(dev: Dev, kamera: str) -> dict:
    c = _camera(dev, kamera)
    return {"kamera_id": c.id, "odam": c.detect_person, "transport": c.detect_vehicle, "ishonch": float(c.min_confidence), "faol": c.is_active,
            "zonalar": [{"id": str(z.id), "name": z.name, "polygon": z.polygon, "objects": z.objects, "direction": z.direction, "cooldown_seconds": z.cooldown_seconds} for z in c.zones if z.is_active]}


@router.post("/live", summary="Jonli holat va (kimdir ko‘rayotgan bo‘lsa) kadr")
def live_frame(dev: LiveDev, kamera: Annotated[str, Form(min_length=1, max_length=80)], meta: Annotated[str, Form(max_length=60_000)],
               kadr: Annotated[UploadFile | None, File()] = None) -> dict:
    c = _camera(dev, kamera)
    try:
        x = LiveMeta.model_validate_json(meta)
    except ValidationError as exc:
        raise invalid("meta", "Jonli kadr ma’lumoti yaroqsiz.") from exc
    t = now()
    if kadr is not None:
        data = storage.read_limited(kadr.file, 1, "kadr")
        if data[:3] != b"\xff\xd8\xff":
            raise AppError(415, "bad_image", "Kadr JPEG bo‘lishi kerak.")
        live.write(c.id, {**x.model_dump(mode="json", exclude={"classes", "source"})}, data)
    if c.last_inference_at is None or (t - c.last_inference_at).total_seconds() > 2:
        c.last_inference_at = t
        c.vision = {"model": x.model, "classes": x.classes, "inference_ms": x.inference_ms, "width": x.width, "height": x.height, "source": x.source}
        dev.db.commit()
    return {"kuzatilmoqda": live.watched(c.id)}

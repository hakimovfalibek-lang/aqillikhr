"""Hodisalar: klassifikatsiya, qabul qilish, status o'tishlari."""
import logging
import re
import uuid
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import models as m
from ..errors import AppError, conflict, invalid
from ..orgsettings import org_settings
from ..timeutil import local
from . import alerts, attendance, notifications, reconciliation
from .reports import jobs

log = logging.getLogger("aqillik")

CATEGORIES = {
    "person_appeared": "Odam paydo bo‘ldi", "person_left": "Odam kadrdan chiqdi",
    "goods_movement": "Tovar harakati", "camera_error": "Kamera ishlamayapti", "other": "Boshqa hodisa",
    "vehicle_detected": "Transport aniqlandi", "zone_breach": "Taqiqlangan zonaga kirish",
    "ppe_violation": "Himoya vositasi yo‘q", "fall_detected": "Odam yiqilishi",
}
# Haqiqiy model yo'q: faqat demo ssenariy yaratadi, qurilmadan qabul qilinmaydi
SIMULATED = {"ppe_violation": "warning", "fall_detected": "critical"}
OBJECTS = {"person": "Odam", "bicycle": "Velosiped", "car": "Yengil avtomobil", "motorcycle": "Mototsikl", "bus": "Avtobus", "truck": "Yuk mashinasi"}
TRANSITIONS: dict[str, set[str]] = {
    "new": {"under_review", "confirmed", "false_positive", "resolved"},
    "under_review": {"confirmed", "false_positive", "resolved"},
    "confirmed": {"resolved", "under_review"},
    "false_positive": {"under_review"},
    "resolved": {"under_review"},
}
CONFIRMED_KINDS = {"inventory_discrepancy", "security_breach", "other"}
NOTE_REQUIRED = {"confirmed", "false_positive"}
OPEN_STATUSES = ("new", "under_review")  # menejer qarorini kutayotganlar

_APOS = str.maketrans({"’": "'", "‘": "'", "ʻ": "'", "ʼ": "'", "`": "'"})


def parse_legacy(text: str) -> tuple[str, int | None]:
    """kamera.py yuboradigan matndan kategoriya va odamlar sonini ajratadi."""
    t = text.translate(_APOS).lower()
    if t.startswith("odam paydo bo'ldi"):
        found = re.search(r"\((\d+)\s*kishi\)", t)
        return "person_appeared", int(found[1]) if found else None
    if t.startswith("odam kadrdan chiqib ketdi"):
        return "person_left", None
    return "other", None


def in_working_hours(w: m.Warehouse, at: datetime) -> bool:
    t = local(at)
    if w.work_start == w.work_end:  # 24 soatlik ombor
        return t.isoweekday() in w.work_days
    if w.work_start < w.work_end:
        return t.isoweekday() in w.work_days and w.work_start <= t.time() < w.work_end
    if t.time() >= w.work_start:
        return t.isoweekday() in w.work_days
    return t.time() < w.work_end and (t - timedelta(days=1)).isoweekday() in w.work_days


def classify(category: str, *, camera: m.Camera | None, warehouse: m.Warehouse | None, at: datetime,
             duty_known: bool, duty_count: int, recon: str, zone: m.CameraZone | None = None) -> tuple[str, str, list[dict]]:
    """(sarlavha, muhimlik, ishlagan qoidalar). Sof funksiya."""
    hits: list[dict] = []

    def hit(rule: str, sev: str, text: str) -> None:
        hits.append({"rule": rule, "severity": sev, "text": text})

    if category == "camera_error":
        closed = warehouse is not None and not in_working_hours(warehouse, at)
        hit("camera_error", "critical" if closed else "warning", "Kamera ish vaqtidan tashqari ishlamay qoldi" if closed else "Kamera ishlamay qoldi")
    elif category in SIMULATED:
        hit("simulated", SIMULATED[category], "Demo ssenariy: hech qanday model bu holatni tahlil qilmagan")
    elif category == "zone_breach":
        name = f"“{zone.name}”" if zone else "O‘chirilgan"
        if zone and zone.schedule == "after_hours" and warehouse and in_working_hours(warehouse, at):
            hit("zone_open", "info", f"{name} zonasi ish vaqtida ochiq")
        else:
            hit("zone_breach", zone.severity if zone else "warning", f"{name} zonasi qoidasi buzildi")
    elif category != "person_left":
        presence = category in ("person_appeared", "goods_movement", "vehicle_detected")
        if presence and warehouse and not in_working_hours(warehouse, at):
            hit("after_hours", "critical", f"Ish vaqtidan tashqari (ish vaqti {warehouse.work_start:%H:%M}–{warehouse.work_end:%H:%M})")
        if presence and camera and camera.zone_type == "restricted":
            hit("restricted_zone", "warning", "Taqiqlangan zona")
        if presence and warehouse and duty_known and duty_count == 0:
            hit("nobody_on_duty", "warning", "Hodisa vaqtida smenada qayd etilgan xodim yo‘q")
        if category == "goods_movement" and recon in ("no_document", "mismatch"):
            hit("document_" + recon, "warning", "Mos 1C hujjati yo‘q" if recon == "no_document" else "1C hujjati bilan mos emas")
        if camera is None:
            hit("unknown_camera", "warning", "Kamera saytda ro‘yxatdan o‘tmagan")
        elif warehouse is None:
            hit("no_warehouse", "warning", "Kamera omborga biriktirilmagan, ish vaqti tekshirilmadi")
        if category == "other" and not hits:
            hit("unclassified", "warning", "Hodisa turi avtomatik aniqlanmadi")
    severity = max((h["severity"] for h in hits), key=notifications.RANK.__getitem__, default="info")
    title = CATEGORIES[category]
    rules = {h["rule"] for h in hits}
    if category == "goods_movement" and rules & {"document_no_document", "document_mismatch"}:
        title = "Hujjatsiz tovar harakati" if "document_no_document" in rules else "Hujjatga mos kelmagan harakat"
    if "after_hours" in rules:
        title = "Ish vaqtidan tashqari transport" if category == "vehicle_detected" else "Ish vaqtidan tashqari harakat"
    return title, severity, hits


def add_history(db: Session, ev: m.Event, action: str, *, user_id: uuid.UUID | None = None, note: str | None = None,
                old: str | None = None, new: str | None = None, channel: str = "system") -> None:
    db.add(m.EventHistory(org_id=ev.org_id, event_id=ev.id, action=action, from_status=old, to_status=new, note=note,
                          user_id=user_id, channel=channel))


def ingest(db: Session, org: m.Organization, *, camera_ref: str, text: str, occurred_at: datetime, key: str, source: str,
           category: str | None = None, ai_confidence: Decimal | None = None, ai_model: str | None = None,
           direction: str | None = None, object_count: Decimal | None = None, product_code: str | None = None,
           employee_code: str | None = None, already_notified: bool = False, clock: dict | None = None,
           object_type: str | None = None, track_id: int | None = None, zone_id: uuid.UUID | None = None, detections: list | None = None,
           media: tuple[str, float] | None = None, title: str | None = None) -> tuple[m.Event, bool, int]:
    """Idempotent. Qaytaradi: (hodisa, dublikatmi, navbatga qo'yilgan xabarlar soni)."""
    E = m.Event
    dup_q = select(E).where(E.org_id == org.id, E.idempotency_key == key)
    if found := db.scalars(dup_q).first():
        return found, True, 0

    C = m.Camera
    cam = (db.scalars(select(C).where(C.org_id == org.id, C.code == camera_ref)).first()
           or db.scalars(select(C).where(C.org_id == org.id, C.name == camera_ref)).first())
    wh = cam.warehouse if cam else None
    parsed, people = parse_legacy(text)
    category = category or parsed
    zone = db.scalars(select(m.CameraZone).where(m.CameraZone.id == zone_id, m.CameraZone.camera_id == cam.id)).first() if zone_id and cam else None
    emp_id = None
    if employee_code:
        emp_id = db.scalar(select(m.Employee.id).where(m.Employee.org_id == org.id, m.Employee.code == employee_code))

    try:
        with db.begin_nested():
            # Tashkilot qatorini yangilash bir vaqtdagi qabulni ketma-ketlashtiradi → raqamlar takrorlanmaydi
            number = db.execute(update(m.Organization).where(m.Organization.id == org.id)
                                .values(event_counter=m.Organization.event_counter + 1)
                                .returning(m.Organization.event_counter)).scalar_one()
            ev = E(org_id=org.id, number=number, camera_id=cam.id if cam else None, camera_label=cam.name if cam else camera_ref,
                   warehouse_id=wh.id if wh else None, zone=cam.zone if cam else None, occurred_at=occurred_at, source=source,
                   category=category, title=CATEGORIES[category], description=text, severity="info", ai_confidence=ai_confidence,
                   ai_model=ai_model, person_count=people, direction=direction, object_count=object_count,
                   product_code=product_code, employee_id=emp_id, idempotency_key=key, object_type=object_type, track_id=track_id, zone_id=zone.id if zone else None,
                   detections=detections or [], media_key=media[0] if media else None, media_at=Decimal(str(round(media[1], 2))) if media else None, is_simulated=category in SIMULATED)
            db.add(ev)
            db.flush()
    except IntegrityError:
        # Ayni kalit bilan parallel so'rov yutdi
        found = db.scalars(dup_q).first()
        if found is None:
            raise
        return found, True, 0

    cfg = org_settings(org)
    res = reconciliation.reconcile(db, ev, cfg.recon_window_minutes) if category == "goods_movement" else None
    if category != "goods_movement" and reconciliation.applicable(ev):
        ev.recon_status = "manual_review"
        ev.recon_details = {"summary": "Kamera tovar miqdori yoki yo‘nalishini yubormagan. Hujjatni qo‘lda tekshiring.",
                            "missing": ["yo‘nalish (kirim/chiqim)", "kuzatilgan miqdor", "mahsulot kodi"], "candidates": []}
    duty_known = bool(wh) and attendance.attendance_in_use(db, org.id, wh.id, occurred_at)
    duty = attendance.on_duty(db, org.id, wh.id, occurred_at) if duty_known else []
    name, ev.severity, ev.rule_hits = classify(category, camera=cam, warehouse=wh, at=occurred_at, duty_known=duty_known, zone=zone,
                                                   duty_count=len(duty), recon=res.status if res else "")
    ev.title = title or name
    if clock:
        ev.rule_hits = [*ev.rule_hits, clock]
        ev.severity = max(ev.severity, clock["severity"], key=notifications.RANK.__getitem__)
    ev.is_incident = ev.severity != "info"
    if not ev.is_incident:
        ev.recon_status, ev.recon_details = ("not_applicable", {}) if res is None else (ev.recon_status, ev.recon_details)
    add_history(db, ev, "received", new="new")
    db.flush()
    db.refresh(ev)
    alerts.for_event(db, org, ev)
    try:
        with db.begin_nested():
            jobs.on_event(db, org, ev, notify=not already_notified)
    except Exception:  # noqa: BLE001 (hisobot qismidagi xato hodisaning o'zini hech qachon yo'qotmasin)
        log.exception("critical report event=%s", ev.id)
    queued = 0
    if already_notified:
        add_history(db, ev, "fallback_notified", note="Server vaqtincha javob bermagani uchun bot xabarni o‘zi yuborgan.")
    else:
        queued = notifications.queue_event(db, org, ev)
    return ev, False, queued


def check_version(ev: m.Event, version: int | None) -> None:
    if version is not None and ev.version != version:
        raise conflict("Hodisa boshqa foydalanuvchi tomonidan yangilandi. Sahifani yangilab, qayta ko‘ring.", "stale")


def transition(db: Session, ev: m.Event, to: str, *, user_id: uuid.UUID, note: str | None, kind: str | None,
               channel: str, version: int | None = None) -> str:
    check_version(ev, version)
    if to not in TRANSITIONS.get(ev.status, set()):
        raise conflict(f"“{notifications.STATUS_LABEL[ev.status]}” holatidan “{notifications.STATUS_LABEL.get(to, to)}” holatiga o‘tib bo‘lmaydi.",
                       "bad_transition")
    note = (note or "").strip() or None
    if channel == "web" and to in NOTE_REQUIRED and not note:
        raise invalid("note", "Qaror sababini yozing.")
    if to == "confirmed":
        if kind not in CONFIRMED_KINDS:
            raise AppError(422, "validation_error", "Tasdiqlash turini tanlang.", {"confirmed_kind": "Tanlang."})
        ev.confirmed_kind = kind
    elif to in ("under_review", "false_positive"):
        ev.confirmed_kind = None
    old, ev.status = ev.status, to
    if to in ("under_review", "confirmed"):
        ev.is_incident = True
        ev.assigned_to = ev.assigned_to or user_id
    ev.version += 1
    add_history(db, ev, "status", user_id=user_id, note=note, old=old, new=to, channel=channel)
    notifications.queue_updates(db, ev)
    return old

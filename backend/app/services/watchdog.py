"""Kamera nazorati: kadr kelmay qolsa hodisa ochiladi va rahbarga xabar ketadi. Kabel kesilishi jim o'tib ketmaydi."""
import logging
import threading
from datetime import datetime, timedelta

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .. import models as m
from ..config import get_settings
from ..db import SessionLocal
from ..timeutil import fmt, now
from . import events, notifications

log = logging.getLogger("aqillik")
LOCK = 727402
QUIET = timedelta(minutes=30)  # tez-tez uzilib turgan kamera har safar alohida xabar bermasin
STALE = timedelta(days=7)      # ancha oldin tashlab qo'yilgan kamera


def _key(cam: m.Camera) -> str:
    return f"camera-down:{cam.id}:{int(cam.last_frame_at.timestamp())}"  # bitta uzilish — bitta hodisa


def _limit() -> timedelta:
    return timedelta(seconds=get_settings().camera_alert_seconds)


def run() -> int:
    n, E, C = 0, m.Event, m.Camera
    with SessionLocal() as db:
        if not db.scalar(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": LOCK}):
            return 0
        t = now()
        rows = db.execute(select(C, m.Organization).join(m.Organization, m.Organization.id == C.org_id)
                          .where(C.is_active, m.Organization.is_demo.is_(False), C.last_frame_at.between(t - STALE, t - _limit()))).all()
        for cam, org in rows:
            last = db.scalars(select(E).where(E.camera_id == cam.id, E.source == "system").order_by(E.number.desc()).limit(1)).first()
            if last and (last.idempotency_key == _key(cam) or last.received_at > t - QUIET):
                continue
            why = cam.last_error if not cam.capture_ok and cam.last_error else "kamera kompyuteridan signal kelmayapti"
            events.ingest(db, org, camera_ref=cam.code, text=f"Oxirgi kadr {fmt(cam.last_frame_at, '%H:%M:%S')} da olingan. Sabab: {why}.",
                          occurred_at=cam.last_frame_at, key=_key(cam), source="system", category="camera_error")
            n += 1
        db.commit()
    return n


def recovered(db: Session, cam: m.Camera, t: datetime) -> None:
    """Kamera qaytganda ochilgan hodisaga izoh yoziladi. Hodisani yopish — menejerning ishi."""
    if cam.last_frame_at is None or t - cam.last_frame_at <= _limit():
        return
    ev = db.scalars(select(m.Event).where(m.Event.org_id == cam.org_id, m.Event.idempotency_key == _key(cam)).with_for_update(of=m.Event)).first()
    if ev:
        note = f"Kamera {fmt(t, '%H:%M')} da qayta ishladi, {round((t - cam.last_frame_at).total_seconds() / 60)} daqiqa ishlamagan."
        ev.description += " " + note
        events.add_history(db, ev, "camera_recovered", note=note)
        notifications.queue_updates(db, ev)


def start(stop: threading.Event) -> None:
    def loop() -> None:
        # Server endi yongan bo'lsa, kameralar signal yuborib ulgursin
        wait = get_settings().camera_alert_seconds + 30.0
        while not stop.wait(wait):
            wait = 30.0
            try:
                run()
            except Exception:  # noqa: BLE001 (nazorat xatosi serverni to'xtatmasin)
                log.exception("watchdog")
    threading.Thread(target=loop, daemon=True, name="watchdog").start()

"""Saqlash muddati: eski dalil fayllari va biometrik shablonlar o'chiriladi. Yozuvlarning o'zi qoladi."""
import logging
import threading
from datetime import timedelta

from sqlalchemy import delete, select, text

from .. import audit, models as m
from ..db import SessionLocal
from ..orgsettings import org_settings
from ..timeutil import now
from . import storage

log = logging.getLogger("aqillik")
LOCK = 727401  # bir nechta server jarayoni bir vaqtda tozalamasin


def run() -> tuple[int, int]:
    with SessionLocal() as db:
        if not db.scalar(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": LOCK}):
            return 0, 0
        V, E, paths = m.EventEvidence, m.Event, []
        for org in db.scalars(select(m.Organization)):
            cut = now() - timedelta(days=org_settings(org).evidence_retention_days)
            # Tasdiqlangan yoki tekshiruvdagi hodisa dalili o'chirilmaydi
            for v in db.scalars(select(V).join(E, E.id == V.event_id).where(V.org_id == org.id, V.created_at < cut, V.purged_at.is_(None), E.status.notin_(["confirmed", "under_review"]), E.confirmed_kind.is_(None))):
                v.purged_at = now()
                paths.append(v.path)
        tpl = db.execute(delete(m.FaceTemplate).where(m.FaceTemplate.expires_at < now())).rowcount
        db.execute(delete(m.UserSession).where(m.UserSession.expires_at < now()))
        db.execute(delete(m.LoginAttempt).where(m.LoginAttempt.created_at < now() - timedelta(days=2)))
        db.execute(delete(m.TelegramLinkCode).where(m.TelegramLinkCode.expires_at < now() - timedelta(days=1)))
        if paths or tpl:
            audit.write(db, org_id=None, actor="Tizim", action="system.retention", entity_type="system", summary=f"Tozalash: {len(paths)} dalil fayli, {tpl} biometrik shablon", channel="system")
        db.commit()
    for p in paths:  # baza saqlangandan keyin: yarim yo'lda uzilsa ham yozuv bilan fayl zid bo'lmaydi
        storage.remove(p)
    return len(paths), tpl


def start(stop: threading.Event) -> None:
    def loop() -> None:
        wait = 60.0
        while not stop.wait(wait):
            wait = 24 * 3600.0
            try:
                run()
            except Exception:  # noqa: BLE001 (tozalash xatosi serverni to'xtatmasin)
                log.exception("retention")
                wait = 3600.0
    threading.Thread(target=loop, daemon=True, name="retention").start()

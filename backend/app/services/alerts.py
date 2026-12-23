"""Saytdagi bildirishnomalar markazi. O'qilgan/o'qilmagan holati har foydalanuvchiniki, Telegramga aloqasi yo'q."""
import uuid

from sqlalchemy import and_, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .. import models as m
from ..orgsettings import org_settings

KINDS = {"zone": "Zona", "person": "Odam", "vehicle": "Transport", "ppe": "Himoya vositasi (demo)", "fall": "Yiqilish (demo)", "goods": "Tovar va 1C", "camera": "Kamera",
         "attendance": "Davomat", "payroll": "Ish haqi", "finance": "Moliya (demo)", "report": "AI hisobot", "other": "Boshqa"}
BY_CATEGORY = {"zone_breach": "zone", "person_appeared": "person", "person_left": "person", "vehicle_detected": "vehicle", "ppe_violation": "ppe", "fall_detected": "fall",
               "goods_movement": "goods", "camera_error": "camera"}


def push(db: Session, org: m.Organization, kind: str, severity: str, title: str, body: str, link: str, permission: str, dedupe: str, event_id: uuid.UUID | None = None) -> None:
    db.execute(insert(m.Alert).values(org_id=org.id, kind=kind, severity=severity, title=title[:200], body=body[:400], link=link, permission=permission, event_id=event_id,
                                      is_demo=org.is_demo, dedupe_key=dedupe).on_conflict_do_nothing(index_elements=["org_id", "dedupe_key"]))


def for_event(db: Session, org: m.Organization, ev: m.Event) -> None:
    cfg, kind = org_settings(org), BY_CATEGORY.get(ev.category, "other")
    if ev.is_incident or (kind == "vehicle" and cfg.notify_vehicle) or (ev.category == "person_appeared" and cfg.notify_person):
        push(db, org, kind, ev.severity, ev.title, f"{ev.camera_label}{', ' + ev.zone if ev.zone else ''}. {ev.description}", f"/hodisalar/{ev.id}", "events.view", f"event:{ev.id}", ev.id)


def visible(org_id: uuid.UUID, perms: set[str]):
    return m.Alert.org_id == org_id, m.Alert.permission.in_(sorted(perms))


def unread(db: Session, org_id: uuid.UUID, user_id: uuid.UUID, perms: set[str]) -> int:
    A, R = m.Alert, m.AlertRead
    return db.scalar(select(func.count()).select_from(A).outerjoin(R, and_(R.alert_id == A.id, R.user_id == user_id)).where(*visible(org_id, perms), R.alert_id.is_(None)))

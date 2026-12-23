import uuid
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from . import models as m
from .deps import Ctx


def plain(v: Any) -> Any:
    if isinstance(v, (datetime, date, time)):
        return v.isoformat()
    if isinstance(v, (Decimal, uuid.UUID)):
        return str(v)
    if isinstance(v, dict):
        return {k: plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, set)):
        return [plain(x) for x in v]
    return v


def write(db: Session, *, org_id: uuid.UUID | None, actor: str, action: str, entity_type: str, entity_id: Any = None,
          summary: str, changes: dict | None = None, user_id: uuid.UUID | None = None, channel: str = "web",
          ip: str | None = None) -> None:
    db.add(m.AuditLog(org_id=org_id, user_id=user_id, actor=actor[:200], channel=channel, action=action,
                      entity_type=entity_type, entity_id=str(entity_id) if entity_id else None,
                      summary=summary[:400], changes=plain(changes or {}), ip=ip))


def log(ctx: Ctx, action: str, entity_type: str, entity_id: Any, summary: str, changes: dict | None = None) -> None:
    write(ctx.db, org_id=ctx.org.id, user_id=ctx.user.id, actor=ctx.actor, action=action, entity_type=entity_type,
          entity_id=entity_id, summary=summary, changes=changes, channel=ctx.channel, ip=ctx.ip)


def apply(obj: Any, data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Maydonlarni yangilaydi va {maydon: {eski, yangi}} farqini qaytaradi."""
    diff = {}
    for k, v in data.items():
        old = getattr(obj, k)
        if old != v:
            diff[k] = {"eski": plain(old), "yangi": plain(v)}
            setattr(obj, k, v)
    return diff

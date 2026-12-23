import secrets
import uuid
from datetime import time, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, select

from .. import audit, models as m
from ..audit import plain
from ..config import get_settings
from ..deps import Ctx, get_owned, require
from ..errors import AppError, conflict, invalid
from ..i18n import _ as T
from ..orgsettings import org_settings
from ..security import limiter, new_token, sha256
from ..services import faceid, notifications as nt, onec
from ..timeutil import fmt, now

router = APIRouter(prefix="/integrations", tags=["Integratsiyalar"])


class KeyIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
    scope: Literal["ingest", "bot"]


ALERT_KINDS = ("zone_breach", "person_appeared", "vehicle_detected", "goods_movement", "camera_error", "ppe_violation", "fall_detected", "other")


class RecipientPatch(BaseModel):
    """Faqat yuborilgan maydonlar o'zgaradi. Kamera va turlar uchun null = hammasi."""
    min_severity: Literal["info", "warning", "critical"] | None = None
    is_blocked: bool | None = None
    camera_ids: list[uuid.UUID] | None = Field(default=None, max_length=200)
    categories: list[Literal[ALERT_KINDS]] | None = None
    quiet_start: time | None = None
    quiet_end: time | None = None
    quiet_critical: bool | None = None
    reports: bool | None = None


class TestIn(BaseModel):
    recipient_id: uuid.UUID | None = None


def bot_state(ctx: Ctx) -> dict:
    I = m.Integration
    row = ctx.db.scalars(select(I).where(I.org_id == ctx.org.id, I.kind == "telegram_bot")).first()
    alive = bool(row and row.last_seen_at and now() - row.last_seen_at < timedelta(seconds=get_settings().bot_online_seconds))
    state = "demo" if ctx.org.is_demo else "connected" if alive and row.ok else "telegram_error" if alive else "disconnected" if row and row.last_seen_at else "never"
    return {"state": state, "username": (row.details or {}).get("username") if row else None, "last_seen_at": row.last_seen_at if row else None,
            "last_success_at": row.last_success_at if row else None, "last_error": row.last_error if row else None, "last_error_at": row.last_error_at if row else None,
            "rejected": (row.details or {}).get("rejected") or 0 if row else 0, "rejected_reason": (row.details or {}).get("rejected_reason") if row else None}


@router.get("")
def overview(ctx: Ctx = require("integrations.view")) -> dict:
    R, K, I = m.TelegramRecipient, m.ApiKey, m.Integration
    recs = ctx.db.scalars(select(R).where(R.org_id == ctx.org.id).order_by(R.created_at))
    keys = ctx.db.scalars(select(K).where(K.org_id == ctx.org.id, K.revoked_at.is_(None)).order_by(K.created_at.desc()))
    oc = ctx.db.scalars(select(I).where(I.org_id == ctx.org.id, I.kind == "onec")).first()
    return plain({
        "telegram": {**bot_state(ctx), "queue": nt.delivery_stats(ctx.db, ctx.org.id), "recipients": [
            {"id": r.id, "name": r.display_name, "source": r.source, "min_severity": r.min_severity, "is_active": r.is_active, "is_blocked": r.is_blocked,
             "allowed": nt.recipient_allowed(ctx.db, r), "mine": r.user_id == ctx.user.id, "camera_ids": r.camera_ids, "categories": r.categories, "quiet_start": r.quiet_start, "quiet_end": r.quiet_end,
             "quiet_critical": r.quiet_critical, "reports": r.reports, "linked": r.user_id is not None, "language": nt.lang_of(r, ctx.org)} for r in recs], "pause_seconds": org_settings(ctx.org).alert_pause_seconds, "alert_kinds": ALERT_KINDS},
        "onec": {"configured": onec.configured_for(ctx.org), "ok": bool(oc and oc.ok), "details": oc.details if oc else {}, "last_success_at": oc.last_success_at if oc else None,
                 "last_error": oc.last_error if oc else None, "last_error_at": oc.last_error_at if oc else None},
        "faceid": {"demo": True, "ready": False, "message": "Demo tashkilotda simulyatsiya"} if ctx.org.is_demo else {"demo": False, **faceid.provider_status()},
        "keys": [{"id": k.id, "name": k.name, "scope": k.scope, "prefix": k.prefix, "created_at": k.created_at, "last_used_at": k.last_used_at} for k in keys],
    })


@router.post("/keys", status_code=201)
def create_key(data: KeyIn, ctx: Ctx = require("integrations.manage")) -> dict:
    if ctx.org.is_demo:
        raise conflict("Demo tashkilotga haqiqiy qurilma ulanmaydi: demo va real yozuvlar aralashmasligi kerak.", "demo_org")
    raw = f"aq_{data.scope}_{new_token(24)}"
    k = m.ApiKey(org_id=ctx.org.id, name=data.name, scope=data.scope, prefix=raw[:14], key_hash=sha256(raw), created_by=ctx.user.id)
    ctx.db.add(k)
    ctx.db.flush()
    audit.log(ctx, "apikey.create", "api_key", k.id, f"API kalit yaratildi: {k.name} ({k.scope})")
    ctx.db.commit()
    return {"id": k.id, "key": raw, "scope": k.scope}


@router.delete("/keys/{kid}", status_code=204)
def revoke_key(kid: uuid.UUID, ctx: Ctx = require("integrations.manage")) -> None:
    k = get_owned(ctx, m.ApiKey, kid, "Kalit")
    k.revoked_at = k.revoked_at or now()
    audit.log(ctx, "apikey.revoke", "api_key", k.id, f"API kalit bekor qilindi: {k.name}")
    ctx.db.commit()


@router.post("/telegram/link-code", status_code=201)
def link_code(ctx: Ctx = require("events.view")) -> dict:
    return issue_link_code(ctx)


def issue_link_code(ctx: Ctx) -> dict:
    if ctx.org.is_demo:
        raise conflict("Demo tashkilotda Telegram ulanmaydi.", "demo_org")
    limiter.check(f"linkcode:{ctx.user.id}", 5)
    code = "".join(secrets.choice("ABCDEFGHJKMNPQRSTUVWXYZ23456789") for _ in range(10))
    ctx.db.add(m.TelegramLinkCode(code_hash=sha256(code), org_id=ctx.org.id, user_id=ctx.user.id, expires_at=now() + timedelta(minutes=15)))
    ctx.db.commit()
    return {"code": code, "command": f"/start {code}", "expires_minutes": 15, "bot_username": bot_state(ctx)["username"]}


@router.patch("/telegram/recipients/{rid}")
def patch_recipient(rid: uuid.UUID, data: RecipientPatch, ctx: Ctx = require("events.view")) -> dict:
    """O'z obunasini har kim o'zi sozlaydi, boshqalarnikini va to'xtatishni faqat integratsiyalarni boshqaradigan rol."""
    r = get_owned(ctx, m.TelegramRecipient, rid, "Qabul qiluvchi")
    v = data.model_dump(exclude_unset=True)
    if not ctx.can("integrations.manage") and (r.user_id != ctx.user.id or "is_blocked" in v):
        raise AppError(403, "forbidden", "Bu amal uchun ruxsatingiz yo‘q.")
    v = {k: x for k, x in v.items() if x is not None or k in ("camera_ids", "categories", "quiet_start", "quiet_end")}
    if v.get("camera_ids"):
        C = m.Camera
        ids = {str(x) for x in v["camera_ids"]}
        if len(ids) != ctx.db.scalar(select(func.count()).select_from(C).where(C.org_id == ctx.org.id, C.id.in_(ids))):
            raise invalid("camera_ids", "Kamera topilmadi.")
        v["camera_ids"] = sorted(ids)
    a, b = v.get("quiet_start", r.quiet_start), v.get("quiet_end", r.quiet_end)
    if (a is None) != (b is None) or a is not None and a == b:
        raise invalid("quiet_end", "Tinch soatlarning boshlanishi va tugashini kiriting, ular har xil bo‘lsin.")
    diff = audit.apply(r, v)
    audit.log(ctx, "telegram.recipient", "recipient", r.id, f"Telegram qabul qiluvchi o‘zgartirildi: {r.display_name}", diff)
    ctx.db.commit()
    return {"ok": True}


@router.post("/telegram/test", status_code=202)
def send_test(data: TestIn | None = None, ctx: Ctx = require("events.view")) -> dict:
    """Test xabarini navbatga qo'yadi. Muvaffaqiyat faqat bot yetkazgach ko'rinadi. Boshqaruvchi hammaga yoki bir kishiga, qolganlar faqat o'ziga yuboradi."""
    limiter.check(f"tgtest:{ctx.org.id}", 5)
    if ctx.org.is_demo:
        raise conflict("Demo tashkilotdan haqiqiy Telegram xabari yuborilmaydi.", "demo_org")
    R = m.TelegramRecipient
    recs = [r for r in ctx.db.scalars(select(R).where(R.org_id == ctx.org.id)) if nt.recipient_allowed(ctx.db, r) and (ctx.can("integrations.manage") or r.user_id == ctx.user.id)
            and (data is None or data.recipient_id is None or r.id == data.recipient_id)]
    if not recs:
        raise AppError(409, "no_recipients", "Ulangan qabul qiluvchi yo‘q. Avval Telegramni ulang.")
    for r in recs:
        ctx.db.add(m.Notification(org_id=ctx.org.id, recipient_id=r.id, kind="test", dedupe_key=f"test:{uuid.uuid4()}",
                                  body=T(f"✅ Aqillik HR test xabari\nTashkilot: {ctx.org.name}\nVaqt: {fmt(now())}", nt.lang_of(r, ctx.org))))
    audit.log(ctx, "telegram.test", "notification", None, f"Test xabari navbatga qo‘yildi ({len(recs)} ta)")
    ctx.db.commit()
    return {"queued": len(recs)}


@router.get("/telegram/notifications")
def log_list(ctx: Ctx = require("integrations.view")) -> list[dict]:
    N = m.Notification
    return plain([{"id": n.id, "kind": n.kind, "status": n.status, "attempts": n.attempts, "recipient": n.recipient.display_name if n.recipient else "O‘chirilgan",
                   "event_id": n.event_id, "report_id": n.report_id, "event_number": n.event.number if n.event else None, "last_error": n.last_error, "created_at": n.created_at, "delivered_at": n.delivered_at,
                   "next_attempt_at": n.next_attempt_at if n.status == "queued" else None}
                  for n in ctx.db.scalars(select(N).where(N.org_id == ctx.org.id, N.kind != "update").order_by(N.created_at.desc()).limit(50))])


@router.post("/telegram/notifications/{nid}/retry")
def retry(nid: uuid.UUID, ctx: Ctx = require("integrations.manage")) -> dict:
    n = get_owned(ctx, m.Notification, nid, "Xabar", lock=True)
    if n.status != "failed":
        raise conflict("Faqat yuborilmagan xabarni qayta urinish mumkin.")
    n.status, n.attempts, n.next_attempt_at = "queued", 0, now()
    audit.log(ctx, "telegram.retry", "notification", n.id, "Xabar qayta navbatga qo‘yildi")
    ctx.db.commit()
    return {"ok": True}


def _onec(ctx: Ctx, run) -> dict:
    if not onec.configured_for(ctx.org):
        raise conflict("1C ulanishi serverda sozlanmagan. Hozircha CSV/XLSX importdan foydalaning.", "onec_not_configured")
    row = nt.get_integration(ctx.db, ctx.org.id, "onec")
    row.last_seen_at = now()
    try:
        res = run()
    except AppError as exc:
        ctx.db.rollback()
        row = nt.get_integration(ctx.db, ctx.org.id, "onec")
        row.ok, row.last_error, row.last_error_at = False, exc.message[:300], now()
        ctx.db.commit()
        raise
    row.ok, row.last_success_at, row.last_error = True, now(), None
    return res


@router.post("/onec/check")
def onec_check(ctx: Ctx = require("integrations.manage")) -> dict:
    res = _onec(ctx, lambda: onec.build_adapter().check_connection())
    nt.get_integration(ctx.db, ctx.org.id, "onec").details = res
    audit.log(ctx, "onec.check", "integration", None, "1C ulanishi tekshirildi")
    ctx.db.commit()
    return res


@router.post("/onec/sync")
def onec_sync(ctx: Ctx = require("integrations.manage")) -> dict:
    res = _onec(ctx, lambda: onec.sync(ctx.db, ctx.org, onec.build_adapter(), now() - timedelta(days=7)))
    audit.log(ctx, "onec.sync", "integration", None, f"1C sinxronlandi: {res['created']} yangi, {res['updated']} yangilandi")
    ctx.db.commit()
    return res

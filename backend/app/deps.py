import hmac
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated, Any, TypeVar

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m
from .config import get_settings
from .db import get_db
from .errors import AppError, not_found
from .i18n import LANGS, current, set_current
from .permissions import ROLE_LABELS, effective
from .security import limiter, sha256
from .timeutil import now

COOKIE = "aq_session"
DB = Annotated[Session, Depends(get_db, scope="function")]  # ulanish javob yuborilishidan oldin qaytadi: sekin yuklab oluvchi uni band qilmaydi
T = TypeVar("T")


@dataclass
class Ctx:
    """So'rov konteksti. org va role har doim bazadan olinadi, brauzer yuborganiga ishonilmaydi."""
    db: Session
    user: m.User
    org: m.Organization
    role: str
    session: m.UserSession
    ip: str | None
    channel: str = "web"
    report_access: bool | None = None
    report_units: list | None = None

    @property
    def perms(self) -> set[str]:
        return effective(self.role, self.report_access)

    def can(self, perm: str) -> bool:
        return perm in self.perms

    @property
    def lang(self) -> str:
        return current()

    @property
    def actor(self) -> str:
        return f"{self.user.full_name} ({ROLE_LABELS[self.role]})"


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def get_ctx(request: Request, db: DB) -> Ctx:
    token = request.cookies.get(COOKIE)
    unauth = AppError(401, "unauthenticated", "Tizimga kiring.")
    if not token:
        raise unauth
    s = db.get(m.UserSession, sha256(token))
    t = now()
    cfg = get_settings()
    if not s or s.expires_at <= t or s.last_seen_at <= t - timedelta(minutes=cfg.session_idle_minutes):
        raise unauth
    row = db.execute(
        select(m.User, m.Organization, m.Membership)
        .join(m.Membership, m.Membership.user_id == m.User.id)
        .join(m.Organization, m.Organization.id == m.Membership.org_id)
        .where(m.User.id == s.user_id, m.Organization.id == s.org_id, m.User.is_active, m.Membership.is_active)
    ).first()
    if not row:
        raise unauth
    lang = request.query_params.get("lang")
    set_current(lang if lang in LANGS else row[0].language)   # hisobda tanlangan til brauzernikidan ustun
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        if not hmac.compare_digest(request.headers.get("X-CSRF-Token", "").encode(), s.csrf_token.encode()):
            raise AppError(403, "csrf", "Xavfsizlik tokeni mos emas. Sahifani yangilang.")
    if t - s.last_seen_at > timedelta(minutes=1):
        s.last_seen_at = t
        db.commit()
    mem = row[2]
    return Ctx(db, row[0], row[1], mem.role, s, client_ip(request), report_access=mem.report_access, report_units=mem.report_units)


def require(*perms: str) -> Any:
    def dep(ctx: Annotated[Ctx, Depends(get_ctx)]) -> Ctx:
        if ctx.user.must_change_password:
            raise AppError(403, "password_change_required", "Avval vaqtinchalik parolni almashtiring.")
        if not all(ctx.can(p) for p in perms):
            raise AppError(403, "forbidden", "Bu amal uchun ruxsatingiz yo‘q.")
        return ctx
    return Depends(dep)


def get_owned(ctx_or_db: Ctx | Session, model: type[T], obj_id: uuid.UUID | None, what: str = "Yozuv",
              org_id: uuid.UUID | None = None, lock: bool = False) -> T:
    """Tenant chegarasidagi yagona o'qish yo'li: boshqa tashkilot yozuvi 404 qaytaradi."""
    if isinstance(ctx_or_db, Ctx):
        db, org_id = ctx_or_db.db, ctx_or_db.org.id
    else:
        db = ctx_or_db
    q = select(model).where(model.id == obj_id, model.org_id == org_id)  # type: ignore[attr-defined]
    if lock:
        q = q.with_for_update(of=model)
    obj = db.scalars(q).first()
    if obj is None:
        raise not_found(what)
    return obj


@dataclass
class DeviceCtx:
    db: Session
    org: m.Organization
    key: m.ApiKey
    ip: str | None


def device(scope: str, lane: str = "", per_minute: int | None = None) -> Callable:
    """lane: alohida hisoblanadigan so'rov turi. Jonli kadrlar hodisalar chegarasini yeb qo'ymasin."""
    def dep(request: Request, db: DB) -> DeviceCtx:
        raw = request.headers.get("X-API-Key", "")
        limit = per_minute or get_settings().ingest_rate_per_minute
        limiter.check(f"apikey-ip{lane}:{client_ip(request)}", limit * 4)
        key = db.scalars(select(m.ApiKey).where(m.ApiKey.key_hash == sha256(raw), m.ApiKey.revoked_at.is_(None))).first() if raw else None
        if key is None or key.scope != scope:
            raise AppError(401, "invalid_api_key", "API kaliti noto‘g‘ri yoki bekor qilingan.")
        limiter.check(f"apikey{lane}:{key.id}", limit)
        if key.last_used_at is None or now() - key.last_used_at > timedelta(minutes=1):
            key.last_used_at = now()
            db.commit()
        return DeviceCtx(db, db.get(m.Organization, key.org_id), key, client_ip(request))
    return dep

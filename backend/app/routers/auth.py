from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, func, select

from .. import audit, models as m
from ..config import get_settings
from ..deps import COOKIE, DB, Ctx, client_ip, get_ctx
from ..errors import AppError, invalid, not_found
from ..i18n import NAMES, set_current
from ..orgsettings import org_settings
from ..permissions import ROLE_LABELS
from ..security import hash_password, new_token, sha256, verify_password
from ..timeutil import now

router = APIRouter(prefix="/auth", tags=["Autentifikatsiya"])
Auth = Annotated[Ctx, Depends(get_ctx)]


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class PasswordIn(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(min_length=10, max_length=200)


class PrefsIn(BaseModel):
    language: Literal["uz", "ru", "en"]


class SwitchIn(BaseModel):
    org_id: str


def me(ctx: Ctx) -> dict:
    orgs = ctx.db.execute(select(m.Organization.id, m.Organization.name, m.Organization.is_demo, m.Membership.role)
                          .join(m.Membership, m.Membership.org_id == m.Organization.id)
                          .where(m.Membership.user_id == ctx.user.id, m.Membership.is_active).order_by(m.Organization.name)).all()
    return {
        "user": {"id": ctx.user.id, "email": ctx.user.email, "full_name": ctx.user.full_name, "must_change_password": ctx.user.must_change_password, "language": ctx.user.language or org_settings(ctx.org).language, "language_chosen": ctx.user.language is not None},
        "org": {"id": ctx.org.id, "name": ctx.org.name, "is_demo": ctx.org.is_demo},
        "role": ctx.role, "role_label": ROLE_LABELS[ctx.role], "permissions": sorted(ctx.perms),
        "csrf_token": ctx.session.csrf_token,
        "organizations": [{"id": o.id, "name": o.name, "is_demo": o.is_demo, "role_label": ROLE_LABELS[o.role]} for o in orgs],
    }


def start_session(db, response: Response, request: Request, user: m.User, org_id) -> m.UserSession:
    cfg = get_settings()
    token = new_token()
    s = m.UserSession(token_hash=sha256(token), user_id=user.id, org_id=org_id, csrf_token=new_token(24), ip=client_ip(request),
                      user_agent=(request.headers.get("User-Agent") or "")[:300], expires_at=now() + timedelta(hours=cfg.session_hours), last_seen_at=now())
    db.add(s)
    response.set_cookie(COOKIE, token, max_age=cfg.session_hours * 3600, httponly=True, samesite="lax", secure=cfg.is_production, path="/")
    return s


@router.post("/login")
def login(data: LoginIn, request: Request, response: Response, db: DB) -> dict:
    cfg, email = get_settings(), data.email.lower()
    since = now() - timedelta(minutes=cfg.login_window_minutes)
    keys = {f"email:{email}": cfg.login_max_failures, f"ip:{client_ip(request)}": cfg.login_max_failures * 6}
    L = m.LoginAttempt
    too_many = AppError(429, "too_many_attempts", f"Urinishlar juda ko‘p. {cfg.login_window_minutes} daqiqadan keyin qayta urining.")
    over = lambda extra: any(db.scalar(select(func.count()).select_from(L).where(L.key == k, L.created_at > since)) >= n + extra for k, n in keys.items())  # noqa: E731
    if over(0):
        raise too_many
    # Urinish parol tekshirilishidan OLDIN yoziladi va qayta sanaladi: parallel so'rovlar chegarani aylanib o'tolmaydi
    mine = [L(key=k) for k in keys]
    db.add_all(mine)
    db.commit()
    ids = [x.id for x in mine]
    if over(1):
        db.execute(delete(L).where(L.id.in_(ids)))
        db.commit()
        raise too_many
    user = db.scalars(select(m.User).where(m.User.email == email)).first()
    ok = verify_password(user.password_hash if user else None, data.password)
    mem = None
    if ok and user.is_active:
        mem = db.scalars(select(m.Membership).join(m.Organization).where(m.Membership.user_id == user.id, m.Membership.is_active)
                         .order_by(m.Organization.is_demo, m.Membership.created_at)).first()
    if mem is None:
        audit.write(db, org_id=None, user_id=user.id if user else None, actor=email, action="auth.login_failed", entity_type="user",
                    summary="Muvaffaqiyatsiz kirish urinishi", ip=client_ip(request))
        db.commit()
        raise AppError(401, "bad_credentials", "Email yoki parol noto‘g‘ri.")
    db.execute(delete(L).where((L.key == f"email:{email}") | L.id.in_(ids)))
    s = start_session(db, response, request, user, mem.org_id)
    user.last_login_at = now()
    audit.write(db, org_id=mem.org_id, user_id=user.id, actor=f"{user.full_name} ({ROLE_LABELS[mem.role]})", action="auth.login", entity_type="user",
                entity_id=user.id, summary="Tizimga kirdi", ip=client_ip(request))
    db.commit()
    return me(Ctx(db, user, mem.org, mem.role, s, client_ip(request)))


@router.get("/me")
def get_me(ctx: Auth) -> dict:
    return me(ctx)


@router.post("/logout", status_code=204)
def logout(ctx: Auth, response: Response) -> None:
    audit.log(ctx, "auth.logout", "user", ctx.user.id, "Tizimdan chiqdi")
    ctx.db.delete(ctx.session)
    ctx.db.commit()
    response.delete_cookie(COOKIE, path="/")


@router.post("/password")
def change_password(data: PasswordIn, ctx: Auth) -> dict:
    if not verify_password(ctx.user.password_hash, data.current_password):
        raise invalid("current_password", "Joriy parol noto‘g‘ri.")
    if data.new_password == data.current_password:
        raise invalid("new_password", "Yangi parol eskisidan farq qilishi kerak.")
    ctx.user.password_hash, ctx.user.must_change_password = hash_password(data.new_password), False
    # Boshqa barcha sessiyalar yopiladi
    ctx.db.execute(delete(m.UserSession).where(m.UserSession.user_id == ctx.user.id, m.UserSession.token_hash != ctx.session.token_hash))
    audit.log(ctx, "auth.password_changed", "user", ctx.user.id, "Parolini o‘zgartirdi")
    ctx.db.commit()
    return me(ctx)


@router.put("/preferences", summary="Shaxsiy til: sayt, hisobot fayllari va Telegram xabarlari shu tilda")
def preferences(data: PrefsIn, ctx: Auth) -> dict:
    if ctx.user.language != data.language:
        old, ctx.user.language = ctx.user.language, data.language
        audit.log(ctx, "auth.language", "user", ctx.user.id, f"Tilni o‘zgartirdi: {NAMES[data.language]}", {"language": {"eski": old, "yangi": data.language}})
        ctx.db.commit()
    set_current(data.language)
    return me(ctx)


@router.post("/switch-org")
def switch_org(data: SwitchIn, ctx: Auth) -> dict:
    row = next((x for x in ctx.db.scalars(select(m.Membership).where(m.Membership.user_id == ctx.user.id, m.Membership.is_active))
                if str(x.org_id) == data.org_id), None)
    if row is None:
        raise not_found("Tashkilot")
    ctx.session.org_id = row.org_id
    ctx.db.commit()
    return me(Ctx(ctx.db, ctx.user, row.org, row.role, ctx.session, ctx.ip))

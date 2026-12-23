import re
import uuid
from datetime import time
from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import BaseModel, EmailStr, Field, StringConstraints, field_validator
from sqlalchemy import delete, func, select

from .. import audit, models as m
from ..deps import Ctx, get_owned, require
from ..errors import AppError, conflict, not_found, invalid
from ..orgsettings import OrgSettings, org_settings
from ..permissions import MANAGEABLE_ROLES, ROLE_LABELS
from ..security import hash_password, new_token
from ..services import finance

router = APIRouter(tags=["Tashkilot"])
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40, pattern=r"^[\w\-./ ]+$")]
Opt = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None
Role = Literal["owner", "director", "manager", "hr", "accountant", "viewer"]


class Days(BaseModel):
    work_days: list[int] = Field(min_length=1, max_length=7)

    @field_validator("work_days")
    @classmethod
    def _days(cls, v: list[int]) -> list[int]:
        if not set(v) <= set(range(1, 8)):
            raise ValueError("Kunlar 1–7 oralig‘ida bo‘lsin")
        return sorted(set(v))


class OrgIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
    tax_id: Annotated[str, StringConstraints(strip_whitespace=True, max_length=20)] | None = None
    address: Opt = None
    phone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] | None = None
    settings: OrgSettings


class WarehouseIn(Days):
    code: Code
    name: Text
    address: Opt = None
    work_start: time
    work_end: time
    is_active: bool = True


class ShiftIn(Days):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    start_time: time
    end_time: time
    break_minutes: int = Field(ge=0, le=480)
    grace_minutes: int = Field(ge=0, le=120)
    is_active: bool = True


class UserIn(BaseModel):
    email: EmailStr
    full_name: Text
    role: Role


class UserPatch(BaseModel):
    role: Role | None = None
    is_active: bool | None = None


def org_out(o: m.Organization) -> dict:
    return {"id": o.id, "name": o.name, "tax_id": o.tax_id, "address": o.address, "phone": o.phone, "is_demo": o.is_demo,
            "settings": org_settings(o).model_dump(mode="json")}


@router.get("/organization")
def get_org(ctx: Ctx = require()) -> dict:
    return org_out(ctx.org)


@router.put("/organization")
def update_org(data: OrgIn, ctx: Ctx = require("org.manage")) -> dict:
    cfg = org_settings(ctx.org).model_copy(update=data.settings.model_dump(exclude_unset=True))
    if cfg.half_day_minutes > cfg.full_day_minutes:
        raise invalid("half_day_minutes", "Yarim kunlik chegara to‘liq kunnikidan katta bo‘lmasin.")
    diff = audit.apply(ctx.org, {**data.model_dump(exclude={"settings"}), "settings": {**org_settings(ctx.org).model_dump(mode="json"), **data.settings.model_dump(mode="json", exclude_unset=True)}})   # yuborilmagan yangi sozlama eski qiymatida qoladi
    audit.log(ctx, "org.update", "organization", ctx.org.id, "Tashkilot sozlamalari yangilandi", diff)
    ctx.db.commit()
    return org_out(ctx.org)


def wh_out(w: m.Warehouse) -> dict:
    return {k: getattr(w, k) for k in ("id", "code", "name", "address", "work_start", "work_end", "work_days", "is_active")}


@router.get("/warehouses")
def warehouses(ctx: Ctx = require()) -> list[dict]:
    return [wh_out(w) for w in ctx.db.scalars(select(m.Warehouse).where(m.Warehouse.org_id == ctx.org.id).order_by(m.Warehouse.name))]


@router.post("/warehouses", status_code=201)
def create_wh(data: WarehouseIn, ctx: Ctx = require("org.manage")) -> dict:
    w = m.Warehouse(org_id=ctx.org.id, **data.model_dump())
    ctx.db.add(w)
    ctx.db.flush()
    finance.sync_unit(ctx.db, w)
    audit.log(ctx, "warehouse.create", "warehouse", w.id, f"Ombor qo‘shildi: {w.name}")
    ctx.db.commit()
    return wh_out(w)


@router.put("/warehouses/{wid}")
def update_wh(wid: uuid.UUID, data: WarehouseIn, ctx: Ctx = require("org.manage")) -> dict:
    w = get_owned(ctx, m.Warehouse, wid, "Ombor")
    diff = audit.apply(w, data.model_dump())
    finance.sync_unit(ctx.db, w)
    audit.log(ctx, "warehouse.update", "warehouse", w.id, f"Ombor yangilandi: {w.name}", diff)
    ctx.db.commit()
    return wh_out(w)


def shift_out(s: m.Shift) -> dict:
    return {k: getattr(s, k) for k in ("id", "name", "start_time", "end_time", "break_minutes", "grace_minutes", "work_days", "is_active")}


@router.get("/shifts")
def shifts(ctx: Ctx = require()) -> list[dict]:
    return [shift_out(s) for s in ctx.db.scalars(select(m.Shift).where(m.Shift.org_id == ctx.org.id).order_by(m.Shift.name))]


@router.post("/shifts", status_code=201)
def create_shift(data: ShiftIn, ctx: Ctx = require("employees.manage")) -> dict:
    if data.start_time == data.end_time:
        raise AppError(422, "validation_error", "Boshlanish va tugash vaqti bir xil bo‘lmasin.", {"end_time": "Boshqa vaqt kiriting."})
    s = m.Shift(org_id=ctx.org.id, **data.model_dump())
    ctx.db.add(s)
    ctx.db.flush()
    audit.log(ctx, "shift.create", "shift", s.id, f"Smena qo‘shildi: {s.name}")
    ctx.db.commit()
    return shift_out(s)


@router.put("/shifts/{sid}")
def update_shift(sid: uuid.UUID, data: ShiftIn, ctx: Ctx = require("employees.manage")) -> dict:
    """O'tgan davomat qayta hisoblanmaydi — yangi qoida keyingi yozuvlarga tegishli."""
    if data.start_time == data.end_time:
        raise AppError(422, "validation_error", "Boshlanish va tugash vaqti bir xil bo‘lmasin.", {"end_time": "Boshqa vaqt kiriting."})
    s = get_owned(ctx, m.Shift, sid, "Smena")
    diff = audit.apply(s, data.model_dump())
    audit.log(ctx, "shift.update", "shift", s.id, f"Smena yangilandi: {s.name}", diff)
    ctx.db.commit()
    return shift_out(s)


# --- Foydalanuvchilar ---
def user_out(x: m.Membership) -> dict:
    return {"id": x.user.id, "email": x.user.email, "full_name": x.user.full_name, "role": x.role, "role_label": ROLE_LABELS[x.role],
            "is_active": x.is_active and x.user.is_active, "last_login_at": x.user.last_login_at, "must_change_password": x.user.must_change_password}


@router.get("/users")
def users(ctx: Ctx = require("users.manage")) -> list[dict]:
    return [user_out(x) for x in ctx.db.scalars(select(m.Membership).join(m.User).where(m.Membership.org_id == ctx.org.id).order_by(m.User.full_name))]


@router.get("/users/assignable")
def assignable(ctx: Ctx = require("events.review")) -> list[dict]:
    """Hodisaga mas'ul qilib tayinlash mumkin bo'lganlar."""
    q = (select(m.Membership).join(m.User).where(m.Membership.org_id == ctx.org.id, m.Membership.is_active, m.User.is_active,
                                                m.Membership.role.in_(["owner", "director", "manager"])).order_by(m.User.full_name))
    return [{"id": x.user.id, "full_name": x.user.full_name, "role_label": ROLE_LABELS[x.role]} for x in ctx.db.scalars(q)]


def _check_role(ctx: Ctx, role: str) -> None:
    if role not in MANAGEABLE_ROLES.get(ctx.role, set()):
        raise AppError(403, "forbidden_role", f"“{ROLE_LABELS[role]}” rolini boshqarish uchun ruxsatingiz yo‘q.")


@router.post("/users", status_code=201)
def create_user(data: UserIn, ctx: Ctx = require("users.manage")) -> dict:
    _check_role(ctx, data.role)
    email = data.email.lower()
    if ctx.db.scalar(select(m.User.id).where(m.User.email == email)):
        # Boshqa tashkilotdagi hisob haqida ma'lumot bermaymiz va uni avtomatik qo'shmaymiz
        raise conflict("Bu email bilan foydalanuvchi qo‘shib bo‘lmaydi. Boshqa email kiriting.", "email_taken")
    temp = new_token(9)
    u = m.User(email=email, full_name=data.full_name, password_hash=hash_password(temp), must_change_password=True)
    ctx.db.add(u)
    ctx.db.flush()
    mem = m.Membership(org_id=ctx.org.id, user_id=u.id, role=data.role)
    ctx.db.add(mem)
    audit.log(ctx, "user.create", "user", u.id, f"Foydalanuvchi qo‘shildi: {u.full_name} ({data.role})")
    ctx.db.commit()
    ctx.db.refresh(mem)
    return {**user_out(mem), "temporary_password": temp}


def _member(ctx: Ctx, uid: uuid.UUID) -> m.Membership:
    x = ctx.db.scalars(select(m.Membership).where(m.Membership.org_id == ctx.org.id, m.Membership.user_id == uid).with_for_update()).first()
    if x is None:
        raise not_found("Foydalanuvchi")
    if uid == ctx.user.id:
        raise conflict("O‘z rolingiz yoki holatingizni o‘zgartira olmaysiz.", "self_change")
    _check_role(ctx, x.role)
    return x


@router.patch("/users/{uid}")
def patch_user(uid: uuid.UUID, data: UserPatch, ctx: Ctx = require("users.manage")) -> dict:
    x = _member(ctx, uid)
    changes = data.model_dump(exclude_none=True)
    if data.role:
        _check_role(ctx, data.role)
    diff = audit.apply(x, changes)
    owners = ctx.db.scalar(select(func.count()).select_from(m.Membership).where(m.Membership.org_id == ctx.org.id, m.Membership.role == "owner", m.Membership.is_active))
    if owners == 0:
        raise conflict("Tashkilotda kamida bitta faol ega bo‘lishi kerak.", "last_owner")
    ctx.db.execute(delete(m.UserSession).where(m.UserSession.user_id == uid, m.UserSession.org_id == ctx.org.id))
    audit.log(ctx, "user.update", "user", uid, f"Foydalanuvchi o‘zgartirildi: {x.user.full_name}", diff)
    ctx.db.commit()
    return user_out(x)


@router.post("/users/{uid}/reset-password")
def reset_password(uid: uuid.UUID, ctx: Ctx = require("users.manage")) -> dict:
    x = _member(ctx, uid)
    others = ctx.db.scalar(select(func.count()).select_from(m.Membership).where(m.Membership.user_id == uid, m.Membership.org_id != ctx.org.id))
    if others:
        raise conflict("Bu foydalanuvchi boshqa tashkilotga ham a’zo. Parolni faqat o‘zi almashtira oladi.", "shared_user")
    temp = new_token(9)
    x.user.password_hash, x.user.must_change_password = hash_password(temp), True
    ctx.db.execute(delete(m.UserSession).where(m.UserSession.user_id == uid))
    audit.log(ctx, "user.reset_password", "user", uid, f"Parol tiklandi: {x.user.full_name}")
    ctx.db.commit()
    return {"temporary_password": temp}


@router.get("/audit-logs")
def audit_logs(ctx: Ctx = require("audit.view"), page: int = 1, action: str | None = None, q: str | None = None, entity_id: str | None = None) -> dict:
    A = m.AuditLog
    cond = [A.org_id == ctx.org.id]
    if action and re.fullmatch(r"[a-z_.]{1,60}", action):
        cond.append(A.action.startswith(action, autoescape=True))
    if entity_id:
        cond.append(A.entity_id == entity_id[:64])
    if q:
        cond.append(A.summary.icontains(q[:80], autoescape=True) | A.actor.icontains(q[:80], autoescape=True))
    page = max(1, min(page, 10_000))
    total = ctx.db.scalar(select(func.count()).select_from(A).where(*cond))
    rows = ctx.db.scalars(select(A).where(*cond).order_by(A.id.desc()).offset((page - 1) * 50).limit(50))
    return {"total": total, "page": page, "page_size": 50, "items": [
        {k: getattr(r, k) for k in ("id", "actor", "channel", "action", "entity_type", "entity_id", "summary", "changes", "ip", "created_at")} for r in rows]}

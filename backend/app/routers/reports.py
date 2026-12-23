"""AI hisobotlar markazi. Har javob joriy foydalanuvchining roli va bo'linmalari bo'yicha view.view() orqali chiqadi."""
import uuid
from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import Select, func, or_, select

from .. import audit, models as m
from ..audit import plain
from ..config import get_settings
from ..deps import Ctx, get_owned, require
from ..errors import AppError, conflict, not_found
from ..models import REPORT_KINDS
from ..orgsettings import org_settings
from ..permissions import ROLE_LABELS
from ..security import limiter
from ..services import demo, finance
from ..services.reports import ai, collect, jobs, pdf, xlsx
from ..services.reports.schema import GROUPS, KINDS, RULES
from ..services.reports.view import Audience, audience, telegram, view, visible_kinds
from ..timeutil import day_bounds, now, today
from . import integrations

router = APIRouter(prefix="/reports", tags=["AI hisobotlar"])
Kind = Literal["daily", "weekly", "monthly", "critical", "financial", "warehouse", "workforce"]
Reader = require("reports.view")
Manager = require("reports.manage")
STATUS = Literal["queued", "generating", "generated", "validated", "failed"]


class ReportIn(BaseModel):
    kind: Literal["daily", "weekly", "monthly", "financial", "warehouse", "workforce"]
    date_from: date | None = None
    date_to: date | None = None
    notify: bool = False

    @model_validator(mode="after")
    def _range(self):
        if self.kind in ("financial", "warehouse", "workforce"):
            if not self.date_from or not self.date_to:
                raise ValueError("Davrni tanlang")
            if self.date_to < self.date_from or (self.date_to - self.date_from).days > 366:
                raise ValueError("Davr bir yildan oshmasin va tugashi boshlanishidan keyin bo‘lsin")
        return self


class RegenIn(BaseModel):
    notify: bool = False


class ScheduleIn(BaseModel):
    kind: Literal["daily", "weekly", "monthly"]
    enabled: bool
    hour: int = Field(ge=0, le=23)
    minute: int = Field(ge=0, le=59)
    weekday: int = Field(default=1, ge=1, le=7)
    month_day: int = Field(default=1, ge=1, le=28)
    telegram: bool = True
    attach_pdf: bool = True
    attach_xlsx: bool = False


class RulesIn(BaseModel):
    alert_zone: bool
    alert_critical: bool
    alert_camera: bool
    alert_safety_count: int = Field(ge=0, le=50)
    alert_discrepancy_qty: int = Field(ge=0, le=100000)
    alert_cooldown_minutes: int = Field(ge=1, le=1440)
    ai_external: bool


class PersonIn(BaseModel):
    units: list[uuid.UUID] = Field(default=[], max_length=50)
    access: bool | None = None
    kinds: list[Kind] | None = None


class CriticalIn(BaseModel):
    scenario: Literal["fall", "mismatch", "camera"] = "fall"


def who(ctx: Ctx) -> Audience:
    a = audience(ctx.role, ctx.report_units, ctx.report_access)
    if a is None:
        raise AppError(403, "forbidden", "Bu amal uchun ruxsatingiz yo‘q.")
    return a


def visible(ctx: Ctx, a: Audience) -> Select:
    """Shu odam ko'rishi mumkin bo'lgan hisobotlar. Bo'linmaga biriktirilgan menejer boshqa omborning kritik hisobotini ro'yxatda ham ko'rmaydi."""
    R, E, U = m.Report, m.Event, m.FinanceUnit
    q = select(R).outerjoin(E, E.id == R.event_id).where(R.org_id == ctx.org.id, R.kind.in_(visible_kinds(a)))
    if a.units:
        mine = select(U.warehouse_id).where(U.org_id == ctx.org.id, U.id.in_([uuid.UUID(u) for u in a.units]), U.warehouse_id.is_not(None))
        q = q.where(or_(R.kind != "critical", E.warehouse_id.in_(mine)))
    return q if ctx.can("reports.manage") else q.where(R.digest.is_not(None))


def get(ctx: Ctx, rid: uuid.UUID) -> m.Report:
    r = ctx.db.scalars(visible(ctx, who(ctx)).where(m.Report.id == rid)).first()
    if r is None:
        raise not_found("Hisobot")
    return r


def seen(ctx: Ctx, rid: uuid.UUID) -> tuple[m.Report, dict]:
    r = get(ctx, rid)
    if r.digest is None:
        raise conflict("Hisobot hali tayyor emas.", "not_ready")
    return r, view(r, who(ctx))


def channels(ctx: Ctx, r: m.Report) -> list[dict]:
    """Kanallar holati. Qabul qiluvchilar ro'yxatini faqat boshqaruvchi ko'radi, qolganlar o'zinikini."""
    out = []
    for x in r.deliveries:
        if x.channel == "telegram" and x.user_id != ctx.user.id and not ctx.can("reports.manage"):
            continue
        st, detail = jobs.delivery_state(x)
        n = x.notification
        out.append({"id": x.id, "channel": x.channel, "status": st, "detail": detail, "recipient": x.user.full_name if x.user else None, "attempts": n.attempts if n else x.attempts, "at": n.delivered_at if n and n.delivered_at else x.updated_at,
                    "can_retry": ctx.can("reports.manage") and (st in ("failed", "cancelled", "not_linked"))})
    return sorted(out, key=lambda c: ("website", "pdf", "xlsx", "telegram").index(c["channel"]))


def card(ctx: Ctx, a: Audience, r: m.Report) -> dict:
    v = None
    if r.digest:
        try:
            v = view(r, a)
        except AppError:      # bo'linma keyin biriktirilgan
            pass
    ch: dict[str, dict] = {}
    for c in channels(ctx, r):
        ch.setdefault(c["channel"], {}).setdefault(c["status"], 0)
        ch[c["channel"]][c["status"]] += 1
    return {"id": r.id, "code": f"H-{r.number:05d}", "kind": r.kind, "kind_label": KINDS[r.kind], "title": v["title"] if v else f"{RULES.get(r.rule, KINDS[r.kind])}: {collect.label(r.kind, r.period_start, r.period_end)}", "status": r.status, "trigger": r.trigger, "is_demo": r.is_demo,
            "period_start": r.period_start, "period_end": r.period_end, "created_at": r.created_at, "generated_at": r.generated_at, "headline": " ".join(s["text"] for s in v["summary"][:2]) if v else None, "engine": v["engine"]["kind"] if v else None,
            "alerts": sum(o["severity"] != "info" for o in v["observations"]) if v else 0, "suppressed": r.suppressed, "channels": ch, "last_error": r.last_error if ctx.can("reports.manage") else None, "attempts": r.attempts, "version": r.dedupe_key.count("#") + 1}


@router.get("", summary="Hisobotlar tarixi")
def listing(ctx: Ctx = Reader, kind: Annotated[list[Kind] | None, Query()] = None, status: STATUS | None = None, delivery: Literal["delivered", "queued", "failed", "simulated", "not_linked"] | None = None, q: Annotated[str | None, Query(max_length=80)] = None,
            date_from: date | None = None, date_to: date | None = None, page: Annotated[int, Query(ge=1, le=10_000)] = 1, page_size: Annotated[int, Query(ge=1, le=100)] = 20) -> dict:
    R, E, D, N = m.Report, m.Event, m.ReportDelivery, m.Notification
    a = who(ctx)
    s = visible(ctx, a)
    if kind:
        s = s.where(R.kind.in_(kind))
    if status:
        s = s.where(R.status == status)
    if date_from:
        s = s.where(R.period_end > day_bounds(date_from)[0])
    if date_to:
        s = s.where(R.period_start < day_bounds(date_to)[1])
    if q and (t := q.strip().lower()):
        num = t.removeprefix("h-").lstrip("0")
        # Faqat hamma ko'radigan maydonlar: hisobot matnidan qidirilsa, yopiq bo'lim mazmunini taxmin qilish mumkin bo'lib qolardi
        s = s.where(or_(R.kind.in_([k for k, v in KINDS.items() if t in v.lower()]), R.rule.in_([k for k, v in RULES.items() if t in v.lower()]), E.title.icontains(t, autoescape=True), *([R.number == int(num)] if num.isdigit() and len(num) < 9 else [])))
    if delivery:
        mine = [] if ctx.can("reports.manage") else [or_(D.channel != "telegram", D.user_id == ctx.user.id)]
        st = func.coalesce(N.status, D.status)
        want = {"queued": ["queued", "leased"], "failed": ["failed", "cancelled"]}.get(delivery, [delivery])
        s = s.where(select(D.id).outerjoin(N, N.id == D.notification_id).where(D.report_id == R.id, st.in_(want), *mine).exists())
    total = ctx.db.scalar(select(func.count()).select_from(s.with_only_columns(R.id).order_by(None).subquery()))
    rows = ctx.db.scalars(s.order_by(R.period_end.desc(), R.created_at.desc(), R.number.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return plain({"total": total, "page": page, "page_size": page_size, "items": [card(ctx, a, r) for r in rows]})


@router.get("/summary", summary="Oxirgi hisobotlar va keyingi avtomatik ishga tushish")
def summary(ctx: Ctx = Reader) -> dict:
    a, R = who(ctx), m.Report
    latest = {}
    for k in visible_kinds(a):
        r = ctx.db.scalars(visible(ctx, a).where(R.kind == k, R.digest.is_not(None)).order_by(R.period_end.desc(), R.created_at.desc()).limit(1)).first()
        if r:
            latest[k] = card(ctx, a, r)
    S = m.ReportSchedule
    nxt = [{"kind": s.kind, "kind_label": KINDS[s.kind], "next_run_at": s.next_run_at} for s in ctx.db.scalars(select(S).where(S.org_id == ctx.org.id, S.enabled).order_by(S.next_run_at)) if s.kind in visible_kinds(a)]
    active = ctx.db.scalar(select(func.count()).select_from(visible(ctx, a).where(R.status.in_(["queued", "generating"])).subquery())) if ctx.can("reports.manage") else 0
    failed = ctx.db.scalar(select(func.count()).select_from(visible(ctx, a).where(R.status == "failed").subquery())) if ctx.can("reports.manage") else 0
    linked = ctx.org.is_demo or bool(ctx.db.scalar(select(func.count()).select_from(m.TelegramRecipient).where(m.TelegramRecipient.org_id == ctx.org.id, m.TelegramRecipient.user_id == ctx.user.id, m.TelegramRecipient.is_active, m.TelegramRecipient.is_blocked.is_(False))))
    return plain({"latest": latest, "next": nxt, "active": active, "failed": failed, "telegram_linked": linked, "kinds": [{"key": k, "label": KINDS[k]} for k in visible_kinds(a) if ctx.org.is_demo or k != "financial"], "groups": [GROUPS[g] for g in a.groups], "ai": ai.configured() and org_settings(ctx.org).ai_external})


def bounds(d: ReportIn):
    t, d0 = now(), today()
    if d.kind == "daily":
        x = d.date_to or d0
        a, b = day_bounds(x)
    elif d.kind == "weekly":
        x = d.date_to or d0 - timedelta(days=1)
        a, b = day_bounds(x - timedelta(days=6))[0], day_bounds(x)[1]
    elif d.kind == "monthly":
        x = (d.date_to or finance.shift_months(d0.replace(day=1), -1)).replace(day=1)
        a, b = day_bounds(x)[0], day_bounds(finance.shift_months(x, 1))[0]
    else:
        a, b = day_bounds(d.date_from)[0], day_bounds(d.date_to)[1]
    if a >= t or a.year < 2000:
        raise AppError(422, "validation_error", "Davr hali boshlanmagan.", {"date_from": "O‘tgan yoki bugungi sanani tanlang."})
    return a, min(b, t)


@router.post("", status_code=201, summary="Hisobotni hozir tuzish")
def create(data: ReportIn, ctx: Ctx = Manager) -> dict:
    limiter.check(f"report:{ctx.org.id}", 20)
    if data.kind == "financial" and not ctx.org.is_demo:
        raise conflict("Moliyaviy modul hozircha faqat demo tashkilotda ishlaydi. Haqiqiy daromad va xarajat ulanmagan.", "finance_not_connected")
    a, b = bounds(data)
    key = f"manual:{data.kind}:{a:%Y%m%d}:{b:%Y%m%d}:{ctx.user.id}:{int(now().timestamp()) // 20}"     # ikki marta bosish bitta hisobot
    r = jobs.enqueue(ctx.db, ctx.org.id, data.kind, a, b, trigger="demo" if ctx.org.is_demo else "manual", key=key, user_id=ctx.user.id, notify=data.notify)
    if r is None:
        r = ctx.db.scalars(select(m.Report).where(m.Report.org_id == ctx.org.id, m.Report.dedupe_key == key)).one()
    else:
        audit.log(ctx, "report.request", "report", r.id, f"Hisobot so‘raldi: {KINDS[r.kind]}")
    ctx.db.commit()
    jobs.kick()
    return {"id": r.id, "status": r.status, "code": f"H-{r.number:05d}"}


@router.post("/telegram/link-code", status_code=201, summary="Hisobotlarni Telegramda olish uchun shaxsiy kod")
def link_code(ctx: Ctx = Reader) -> dict:
    """HR va hisobchi hodisa xabarini olmaydi (events.view yo'q), lekin o'z hisobotini oladi."""
    return integrations.issue_link_code(ctx)


@router.get("/settings", summary="Jadval, kritik qoidalar, qabul qiluvchilar va AI holati")
def settings(ctx: Ctx = Manager) -> dict:
    jobs.ensure_schedules(ctx.db, ctx.org.id)
    ctx.db.commit()
    S, T, U, cfg = m.ReportSchedule, m.TelegramRecipient, m.FinanceUnit, org_settings(ctx.org)
    linked = set(ctx.db.scalars(select(T.user_id).where(T.org_id == ctx.org.id, T.is_active, T.is_blocked.is_(False), T.user_id.is_not(None))))
    people = []
    for x in ctx.db.scalars(select(m.Membership).join(m.User).where(m.Membership.org_id == ctx.org.id, m.Membership.is_active, m.User.is_active).order_by(m.User.full_name)):
        a = audience(x.role, x.report_units, x.report_access)
        full = audience(x.role, x.report_units, True)
        people.append({"user_id": x.user_id, "name": x.user.full_name, "role": x.role, "role_label": ROLE_LABELS[x.role], "access": x.report_access, "receives": a is not None, "groups": [GROUPS[g] for g in (a or full).groups], "units": x.report_units, "kinds": x.report_kinds,
                       "available_kinds": visible_kinds(a or full), "scopable": x.role in ("manager", "hr", "viewer"), "telegram": "demo" if ctx.org.is_demo else "linked" if x.user_id in linked else "not_linked"})
    return plain({"schedules": [{k: getattr(s, k) for k in ("kind", "enabled", "hour", "minute", "weekday", "month_day", "telegram", "attach_pdf", "attach_xlsx", "next_run_at", "last_run_at")} | {"kind_label": KINDS[s.kind]} for s in sorted(ctx.db.scalars(select(S).where(S.org_id == ctx.org.id)), key=lambda s: ("daily", "weekly", "monthly").index(s.kind))],
                  "rules": {k: getattr(cfg, k) for k in RulesIn.model_fields}, "people": people, "units": [{"id": u.id, "name": u.name, "kind": u.kind} for u in ctx.db.scalars(select(U).where(U.org_id == ctx.org.id, U.is_active).order_by(U.kind, U.name))],
                  "kinds": [{"key": k, "label": KINDS[k]} for k in REPORT_KINDS], "ai": {"configured": ai.configured(), "enabled": cfg.ai_external, "model": get_settings().ai_model if ai.configured() else None}, "worker": get_settings().report_worker})


@router.put("/schedules")
def put_schedule(data: ScheduleIn, ctx: Ctx = Manager) -> dict:
    kind = data.kind
    jobs.ensure_schedules(ctx.db, ctx.org.id)
    s = ctx.db.scalars(select(m.ReportSchedule).where(m.ReportSchedule.org_id == ctx.org.id, m.ReportSchedule.kind == kind).with_for_update()).one()
    diff = audit.apply(s, data.model_dump())
    s.next_run_at = jobs.next_run(s, now())      # o'chirib-yoqilganda o'tib ketgan vaqtlar uchun hisobot yog'ilmaydi
    audit.log(ctx, "report.schedule", "report_schedule", s.id, f"Hisobot jadvali o‘zgartirildi: {KINDS[kind]}", diff)
    ctx.db.commit()
    return plain({"kind": kind, "next_run_at": s.next_run_at})


@router.put("/rules")
def put_rules(data: RulesIn, ctx: Ctx = Manager) -> dict:
    diff = audit.apply(ctx.org, {"settings": {**org_settings(ctx.org).model_dump(mode="json"), **data.model_dump()}})
    audit.log(ctx, "report.rules", "organization", ctx.org.id, "Kritik hisobot qoidalari o‘zgartirildi", diff)
    ctx.db.commit()
    return data.model_dump()


@router.put("/people/{uid}", summary="Kim nimani oladi")
def put_person(uid: uuid.UUID, data: PersonIn, ctx: Ctx = require("reports.manage", "users.manage")) -> dict:
    x = ctx.db.scalars(select(m.Membership).where(m.Membership.org_id == ctx.org.id, m.Membership.user_id == uid).with_for_update()).first()
    if x is None:
        raise not_found("Foydalanuvchi")
    if x.role == "owner" and ctx.role != "owner":
        raise AppError(403, "forbidden_role", "Egasining sozlamasini faqat o‘zi o‘zgartiradi.")
    if data.access is False and uid == ctx.user.id:
        raise conflict("O‘z ruxsatingizni o‘chira olmaysiz.", "self_change")
    have = set(ctx.db.scalars(select(m.FinanceUnit.id).where(m.FinanceUnit.org_id == ctx.org.id)))
    if not set(data.units) <= have:
        raise not_found("Bo‘linma")
    diff = audit.apply(x, {"report_units": sorted({str(u) for u in data.units}), "report_access": data.access, "report_kinds": data.kinds})
    audit.log(ctx, "report.access", "user", uid, f"Hisobot ruxsati o‘zgartirildi: {x.user.full_name}", diff)
    ctx.db.commit()
    a = audience(x.role, x.report_units, x.report_access)
    return {"receives": a is not None, "groups": [GROUPS[g] for g in a.groups] if a else []}


@router.post("/demo/critical", status_code=201, summary="Demo: kritik signal simulyatsiyasi")
def demo_critical(data: CriticalIn, ctx: Ctx = Manager) -> dict:
    demo.only_demo(ctx.org)
    limiter.check(f"democrit:{ctx.org.id}", 20)
    before = ctx.org.report_counter
    ev = demo.critical(ctx.db, ctx.org, data.scenario)
    audit.log(ctx, "demo.critical", "event", ev.id, f"Demo kritik signal: №{ev.number} {ev.title}")
    ctx.db.commit()
    jobs.kick()
    R = m.Report
    r = ctx.db.scalars(select(R).where(R.org_id == ctx.org.id, R.event_id == ev.id).order_by(R.number).limit(1)).first()
    if r is None:      # takror oralig'i: yangi xabar emas, oldingisiga qo'shildi
        r = ctx.db.scalars(select(R).join(m.Event, m.Event.id == R.event_id).where(R.org_id == ctx.org.id, R.kind == "critical", m.Event.camera_id == ev.camera_id, R.suppressed > 0).order_by(R.number.desc()).limit(1)).first()
        return {"id": r.id if r else None, "event_number": ev.number, "suppressed": True, "code": f"H-{r.number:05d}" if r else None}
    return {"id": r.id, "event_number": ev.number, "suppressed": r.number <= before, "code": f"H-{r.number:05d}"}


@router.get("/{rid}")
def detail(rid: uuid.UUID, ctx: Ctx = Reader) -> dict:
    a, r = who(ctx), get(ctx, rid)
    R = m.Report
    root = r.dedupe_key.split("#")[0]
    versions = [{"id": x.id, "code": f"H-{x.number:05d}", "created_at": x.created_at, "status": x.status} for x in ctx.db.scalars(visible(ctx, a).where(or_(R.dedupe_key == root, R.dedupe_key.startswith(root + "#", autoescape=True))).order_by(R.number))]
    v = view(r, a) if r.digest else None
    if v:
        v = {k: x for k, x in v.items() if k != "events"} | ({"finance": {k: x for k, x in v["finance"].items() if k != "entries"}} if "finance" in v else {})    # to'liq ro'yxatlar Excelda
        if "payroll" in v:
            v["payroll"] = {"periods": v["payroll"]["periods"]}
    return plain({**card(ctx, a, r), "report": v, "deliveries": channels(ctx, r), "versions": versions if len(versions) > 1 else [], "creator": r.creator.full_name if r.creator else None})


@router.get("/{rid}/telegram", summary="Telegram xabarining ko‘rinishi (joriy foydalanuvchi yoki tanlangan rol uchun)")
def telegram_preview(rid: uuid.UUID, ctx: Ctx = Reader, role: Literal["director", "manager", "hr", "accountant"] | None = None) -> dict:
    r, v = seen(ctx, rid)
    if role and ctx.can("reports.manage"):
        a = audience(role, [], None)
        if r.kind not in visible_kinds(a) or not set(a.groups) & set(r.data["groups"]):
            return {"text": None, "role_label": ROLE_LABELS[role], "simulated": r.is_demo, "attach_pdf": False}
        v = view(r, a)
    return {"text": telegram(v, lang=ctx.lang), "role_label": v["scope"]["role"], "simulated": r.is_demo, "attach_pdf": jobs.wants_pdf(ctx.db, r)}


def _file(ctx: Ctx, rid: uuid.UUID, ext: str) -> Response:
    limiter.check(f"reportfile:{ctx.user.id}", 60)
    r, v = seen(ctx, rid)
    body = (pdf.build if ext == "pdf" else xlsx.build)(v)
    audit.log(ctx, "report.download", "report", r.id, f"H-{r.number:05d} yuklandi ({ext.upper()})")
    ctx.db.commit()
    mime = "application/pdf" if ext == "pdf" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(body, media_type=mime, headers={"Content-Disposition": f'attachment; filename="aqillik-hr-{r.kind}-H-{r.number:05d}.{ext}"', "Cache-Control": "no-store"})


@router.get("/{rid}/pdf", response_class=Response, summary="PDF, joriy ruxsatga ko‘ra")
def pdf_file(rid: uuid.UUID, ctx: Ctx = Reader) -> Response:
    return _file(ctx, rid, "pdf")


@router.get("/{rid}/xlsx", response_class=Response, summary="Excel, joriy ruxsatga ko‘ra")
def xlsx_file(rid: uuid.UUID, ctx: Ctx = Reader) -> Response:
    return _file(ctx, rid, "xlsx")


@router.post("/{rid}/regenerate", status_code=201, summary="Shu davrni qayta hisoblash. Eski nusxa o‘zgarmaydi, yangisi yaratiladi")
def regenerate(rid: uuid.UUID, data: RegenIn, ctx: Ctx = Manager) -> dict:
    limiter.check(f"report:{ctx.org.id}", 20)
    r = get(ctx, rid)
    if r.status in ("queued", "generating"):
        raise conflict("Hisobot hozir tuzilmoqda.", "busy")
    if r.status == "failed":       # tayyor nusxa yo'q: o'sha hisobotning o'zi qayta uriniladi
        r.status, r.attempts, r.next_attempt_at, r.last_error = "queued", 0, now(), None
        new = r
    else:
        root = r.dedupe_key.split("#")[0]
        n = ctx.db.scalar(select(func.count()).select_from(m.Report).where(m.Report.org_id == ctx.org.id, or_(m.Report.dedupe_key == root, m.Report.dedupe_key.startswith(root + "#", autoescape=True))))
        new = jobs.enqueue(ctx.db, ctx.org.id, r.kind, r.period_start, r.period_end, trigger="manual", key=f"{root}#{n + 1}", user_id=ctx.user.id, event_id=r.event_id, rule=r.rule, notify=data.notify, replaces=r.id)
        if new is None:
            raise conflict("Boshqa foydalanuvchi hozirgina qayta tuzdi. Sahifani yangilang.", "busy")
    audit.log(ctx, "report.regenerate", "report", new.id, f"H-{r.number:05d} qayta tuzishga qo‘yildi")
    ctx.db.commit()
    jobs.kick()
    return {"id": new.id, "status": new.status, "code": f"H-{new.number:05d}"}


@router.post("/{rid}/deliveries/{did}/retry", summary="Bitta kanalni qayta yuborish")
def retry(rid: uuid.UUID, did: uuid.UUID, ctx: Ctx = Manager) -> dict:
    r = get(ctx, rid)
    x = get_owned(ctx, m.ReportDelivery, did, "Yetkazish", lock=True)
    if x.report_id != r.id:
        raise not_found("Yetkazish")
    st, _ = jobs.delivery_state(x)
    if st not in ("failed", "cancelled", "not_linked"):
        raise conflict("Bu kanal qayta yuborishni talab qilmaydi.", "not_failed")
    jobs.retry(ctx.db, r, x)
    audit.log(ctx, "report.retry", "report", r.id, f"H-{r.number:05d} qayta yuborildi: {x.channel}")
    ctx.db.commit()
    ctx.db.refresh(x)
    return {"status": jobs.delivery_state(x)[0]}


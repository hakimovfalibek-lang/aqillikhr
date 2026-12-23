"""Bot xizmati uchun API (X-API-Key, scope=bot). Bot token bu yerga hech qachon kelmaydi."""
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from starlette.background import BackgroundTask

from .. import audit, models as m
from ..config import get_settings
from ..deps import DeviceCtx, device, get_owned
from ..errors import AppError, not_found
from ..i18n import _ as T, set_current, use
from ..orgsettings import org_settings
from ..permissions import ROLE_LABELS, ROLE_PERMISSIONS
from ..security import limiter, sha256
from ..services import events, notifications as nt, reconciliation, storage, video
from ..services.reports import jobs, pdf, xlsx
from ..timeutil import day_bounds, fmt, now, today

router = APIRouter(prefix="/bot", tags=["Telegram bot xizmati"])
Dev = Annotated[DeviceCtx, Depends(device("bot"))]


class Beat(BaseModel):
    username: str | None = Field(default=None, max_length=64)
    telegram_ok: bool
    error: str | None = Field(default=None, max_length=300)
    version: str | None = Field(default=None, max_length=30)
    rejected: int = Field(default=0, ge=0, description="Sayt qabul qilmagani uchun bot kompyuterida qolgan hodisalar")
    rejected_reason: str | None = Field(default=None, max_length=300)


class LinkIn(BaseModel):
    code: str = Field(min_length=4, max_length=64)
    chat_id: int
    name: str = Field(default="", max_length=150)


class LegacyIn(BaseModel):
    chat_ids: list[int] = Field(max_length=500)
    resubscribe: bool = False


class ChatIn(BaseModel):
    chat_id: int


class LeaseIn(BaseModel):
    limit: int = Field(default=10, ge=1, le=50)
    media: bool = Field(default=False, description="Bot klip va Excel yubora oladi (1.3+)")


class ResultIn(BaseModel):
    ok: bool
    message_id: int | None = None
    error: str | None = Field(default=None, max_length=300)
    permanent: bool = False
    retry_after: int | None = Field(default=None, ge=0, le=3600)


class ActionIn(BaseModel):
    chat_id: int
    event_id: uuid.UUID
    action: Literal["normal", "investigate", "recheck", "seen", "confirm", "false_alarm"]
    seen_status: Literal["new", "under_review", "confirmed", "false_positive", "resolved"] = "new"  # tugma bosilgan xabarda ko'rinib turgan holat


@router.post("/heartbeat")
def heartbeat(data: Beat, dev: Dev) -> dict:
    row = nt.get_integration(dev.db, dev.org.id, "telegram_bot")
    row.ok, row.last_seen_at = data.telegram_ok, now()
    row.details = {"username": data.username, "version": data.version, "rejected": data.rejected, "rejected_reason": data.rejected_reason}
    if data.error:
        row.last_error, row.last_error_at = data.error, now()
    dev.db.commit()
    R = m.TelegramRecipient
    # Bot sayt ishlamay qolganda ham faqat shu chatlarga yozadi
    ok = [r for r in dev.db.scalars(select(R).where(R.org_id == dev.org.id)) if nt.recipient_allowed(dev.db, r)]
    return {"ok": True, "allowed_chats": [r.chat_id for r in ok], "chat_langs": {str(r.chat_id): nt.lang_of(r, dev.org) for r in ok}}


def recipient(dev: DeviceCtx, chat_id: int) -> m.TelegramRecipient | None:
    R = m.TelegramRecipient
    r = dev.db.scalars(select(R).where(R.org_id == dev.org.id, R.chat_id == chat_id)).first()
    set_current(nt.lang_of(r, dev.org))     # javob va xato matni shu odam tilida
    return r


def allowed(dev: DeviceCtx, chat_id: int) -> m.TelegramRecipient:
    r = recipient(dev, chat_id)
    if r is None or not nt.recipient_allowed(dev.db, r):
        raise AppError(403, "chat_not_allowed", "Bu chat ulanmagan yoki ruxsati yo‘q.")
    return r


@router.post("/link")
def link(data: LinkIn, dev: Dev) -> dict:
    """Saytda olingan bir martalik kodni foydalanuvchining chatiga bog'laydi."""
    limiter.check(f"link:{dev.org.id}:{data.chat_id}", 10)
    L = m.TelegramLinkCode
    c = dev.db.scalars(select(L).where(L.code_hash == sha256(data.code.strip().upper()), L.org_id == dev.org.id, L.used_at.is_(None), L.expires_at > now()).with_for_update()).first()
    if c is None:
        raise AppError(404, "bad_code", "Kod noto‘g‘ri yoki muddati o‘tgan.")
    c.used_at = now()
    user = dev.db.get(m.User, c.user_id)
    r = recipient(dev, data.chat_id)
    if r is None:
        r = m.TelegramRecipient(org_id=dev.org.id, chat_id=data.chat_id, min_severity=org_settings(dev.org).default_min_severity, display_name="", source="link")
        dev.db.add(r)
    elif r.is_blocked:
        raise AppError(403, "blocked", "Bu chat administrator tomonidan bloklangan.")
    r.user_id, r.source, r.display_name, r.is_active = user.id, "link", user.full_name, True
    audit.write(dev.db, org_id=dev.org.id, user_id=user.id, actor=user.full_name, action="telegram.link", entity_type="recipient", entity_id=None,
                summary=f"Telegram ulandi: {user.full_name}", channel="telegram")
    dev.db.commit()
    return {"full_name": user.full_name, "org": dev.org.name, "lang": nt.lang_of(r, dev.org)}


@router.post("/legacy-chats")
def legacy(data: LegacyIn, dev: Dev) -> dict:
    """KIRISH_KODI bilan ilgari ulangan chatlarni saytga ko'chiradi. Admin bloklaganlari tiklanmaydi."""
    n = 0
    for cid in set(data.chat_ids):
        r = recipient(dev, cid)
        if r is None:
            dev.db.add(m.TelegramRecipient(org_id=dev.org.id, chat_id=cid, display_name=f"Bot kodi bilan ulangan (…{str(cid)[-4:]})", source="legacy_code",
                                           min_severity=org_settings(dev.org).default_min_severity))
            n += 1
        elif data.resubscribe and not r.is_blocked:
            r.is_active = True
    if n:
        audit.write(dev.db, org_id=dev.org.id, actor="Telegram bot", action="telegram.legacy_sync", entity_type="recipient", summary=f"{n} ta mavjud chat ko‘chirildi", channel="telegram")
    dev.db.commit()
    return {"added": n}


@router.post("/unsubscribe")
def unsubscribe(data: ChatIn, dev: Dev) -> dict:
    r = recipient(dev, data.chat_id)
    if r:
        r.is_active = False
        dev.db.commit()
    return {"ok": True}


@router.post("/notifications/lease")
def lease(data: LeaseIn, dev: Dev) -> dict:
    rows = nt.lease(dev.db, dev.org.id, data.limit, data.media)
    items = [{"id": n.id, "chat_id": n.recipient.chat_id, "text": n.body, "kind": n.kind, "event_id": n.event_id,
              "url": nt.event_url(n.event) if n.event else None, "has_image": bool(n.event and any(e.kind == "image" and not e.purged_at for e in n.event.evidence)),
              "can_act": n.recipient.user_id is not None, "status": n.event.status if n.event else None, "message_id": n.telegram_message_id,
              "event_key": n.event.idempotency_key if n.event else None, "report_id": n.report_id, "lang": nt.lang_of(n.recipient, dev.org), "attach_pdf": False, "file_name": None,
              "can_recheck": bool(n.event and n.event.category == "goods_movement"), "reply_to": p.telegram_message_id if n.kind in ("clip", "report_xlsx") and (p := nt.parent(dev.db, n)) else None} for n in rows]
    for x in items:
        if x["report_id"]:
            r = dev.db.get(m.Report, x["report_id"])
            x |= {"url": f"{get_settings().public_url.rstrip('/')}/ai-hisobotlar/{r.id}", "attach_pdf": jobs.wants_pdf(dev.db, r), "file_name": f"aqillik-hr-H-{r.number:05d}.{'xlsx' if x['kind'] == 'report_xlsx' else 'pdf'}"}
    dev.db.commit()
    return {"items": items}


@router.post("/notifications/{nid}/result")
def result(nid: uuid.UUID, data: ResultIn, dev: Dev) -> dict:
    n = get_owned(dev.db, m.Notification, nid, "Xabar", org_id=dev.org.id, lock=True)
    nt.finish(dev.db, n, ok=data.ok, message_id=data.message_id, error=data.error, permanent=data.permanent, retry_after=data.retry_after)
    dev.db.commit()
    return {"status": n.status}


@router.get("/notifications/{nid}/pdf", summary="Hisobotning PDF nusxasi, faqat shu xabar egasining roliga ko‘ra")
def report_pdf(nid: uuid.UUID, dev: Dev) -> Response:
    n = get_owned(dev.db, m.Notification, nid, "Xabar", org_id=dev.org.id)
    v = jobs.for_recipient(dev.db, n) if n.kind == "report" and n.status == "leased" else None
    if v is None:
        raise not_found("Hisobot")
    with use(nt.lang_of(n.recipient, dev.org)):
        body = pdf.build(v)
    return Response(body, media_type="application/pdf", headers={"Cache-Control": "no-store"})


@router.get("/notifications/{nid}/xlsx", summary="Hisobotning Excel nusxasi, faqat shu xabar egasining roliga ko‘ra")
def report_xlsx(nid: uuid.UUID, dev: Dev) -> Response:
    n = get_owned(dev.db, m.Notification, nid, "Xabar", org_id=dev.org.id)
    v = jobs.for_recipient(dev.db, n) if n.kind == "report_xlsx" and n.status == "leased" else None
    if v is None:
        raise not_found("Hisobot")
    with use(nt.lang_of(n.recipient, dev.org)):
        body = xlsx.build(v)
    return Response(body, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Cache-Control": "no-store"})


@router.get("/events/{eid}/video", summary="Hodisa klipi. Telegram uchun MP4 (WebM bo‘lsa o‘tkaziladi)")
def clip(eid: uuid.UUID, dev: Dev) -> FileResponse:
    V = m.EventEvidence
    x = dev.db.scalars(select(V).where(V.org_id == dev.org.id, V.event_id == eid, V.kind == "video", V.purged_at.is_(None))).first()
    if x is None:
        raise not_found("Video")
    src = storage.resolve(x.path)
    if x.mime == "video/mp4":
        return FileResponse(src, media_type=x.mime)
    dev.db.close()      # o'tkazish paytida baza ulanishi band turmasin
    out = video.to_mp4(src)
    return FileResponse(out, media_type="video/mp4", background=BackgroundTask(out.unlink, missing_ok=True)) if out else FileResponse(src, media_type=x.mime)


@router.get("/events/{eid}/image")
def image(eid: uuid.UUID, dev: Dev) -> FileResponse:
    V = m.EventEvidence
    x = dev.db.scalars(select(V).where(V.org_id == dev.org.id, V.event_id == eid, V.kind == "image", V.purged_at.is_(None))).first()
    if x is None:
        raise not_found("Rasm")
    return FileResponse(storage.resolve(x.path), media_type=x.mime)


@router.get("/report")
def report(dev: Dev, chat_id: Annotated[int, Query()], kind: Literal["today", "pending", "latest"] = "today") -> dict:
    who = allowed(dev, chat_id)
    lang = nt.lang_of(who, dev.org)
    E, db = m.Event, dev.db
    base = (E.org_id == dev.org.id,)
    if kind == "today":
        d0, d1 = day_bounds(today())
        day = (*base, E.occurred_at >= d0, E.occurred_at < d1)
        total = db.scalar(select(func.count()).select_from(E).where(*day))
        if not total:
            return {"text": f"📊 {today():%d.%m.%Y}: bugun hodisa qayd etilmagan."}
        inc = db.scalar(select(func.count()).select_from(E).where(*day, E.is_incident))
        open_ = db.scalar(select(func.count()).select_from(E).where(*day, E.is_incident, E.status.in_(events.OPEN_STATUSES)))
        nodoc = db.scalar(select(func.count()).select_from(E).where(*day, E.is_incident, E.recon_status.in_(["no_document", "mismatch"])))
        last = db.scalars(select(E).where(*day).order_by(E.occurred_at.desc()).limit(10))
        rows = [T(f"📊 {today():%d.%m.%Y} hisoboti — {dev.org.name}"), T(f"Jami hodisa: {total}"), T(f"Tekshiruv talab qiladigan: {inc}"), T(f"Hali yopilmagan: {open_}"),
                T(f"Hujjatga mos kelmagan: {nodoc}"), "", T("Oxirgilari:")]
        return {"text": "\n".join(rows + [f"#{e.number} · {fmt(e.occurred_at, '%H:%M')} · {e.camera_label} · {T(e.title)}" for e in last])}
    if kind == "pending":
        q = select(E).where(*base, E.is_incident, E.status.in_(events.OPEN_STATUSES))
        n = db.scalar(select(func.count()).select_from(q.subquery()))
        if not n:
            return {"text": "✅ Ochiq hodisa yo‘q."}
        mark = {"critical": "🔴", "warning": "🟠", "info": "🔵"}
        rows = [f"{mark[e.severity]} #{e.number} · {fmt(e.occurred_at, '%d.%m %H:%M')} · {e.camera_label} · {T(e.title)} ({T(nt.STATUS_LABEL[e.status])})"
                for e in db.scalars(q.order_by(E.occurred_at.desc()).limit(15))]
        return {"text": "\n".join([T(f"🔍 Ochiq hodisalar: {n}"), *rows])}
    e = db.scalars(select(E).where(*base, E.is_incident).order_by(E.occurred_at.desc()).limit(1)).first()
    if e is None:
        return {"text": "Hali hodisa yo‘q."}
    return {"lang": lang, "text": nt.event_text(e, dev.org.name, lang), "event_id": e.id, "url": nt.event_url(e), "status": e.status, "can_recheck": e.category == "goods_movement", "can_act": who.user_id is not None, "has_image": any(x.kind == "image" and not x.purged_at for x in e.evidence)}


# Birinchi bosish "Ko'rildi": hodisa tekshiruvga olinadi va shu menejerga biriktiriladi. Buzilishni tasdiqlash alohida, ikkinchi bosish: bitta tasodifiy tegish qaror bo'lib qolmaydi
DECISION = {"normal": ("resolved", "Telegram orqali: normal jarayon"), "investigate": ("under_review", None), "seen": ("under_review", None),
            "confirm": ("confirmed", "Telegram orqali tasdiqlandi"), "false_alarm": ("false_positive", "Telegram orqali: soxta signal")}


def confirmed_kind(e: m.Event) -> str:
    if e.category == "goods_movement":
        return "inventory_discrepancy" if e.recon_status in ("mismatch", "no_document") else "other"
    return "other" if e.category in ("camera_error", "other") else "security_breach"


@router.post("/action")
def action(data: ActionIn, dev: Dev) -> dict:
    """Telegram tugmasi. Faqat saytga bog'langan va ruxsati bor foydalanuvchi nomidan bajariladi."""
    r = allowed(dev, data.chat_id)
    if r.user_id is None:
        raise AppError(403, "not_linked", "Tugmalar uchun saytda “Telegramni ulash” orqali shaxsiy kod oling.")
    role = dev.db.scalar(select(m.Membership.role).where(m.Membership.org_id == dev.org.id, m.Membership.user_id == r.user_id, m.Membership.is_active))
    if "events.review" not in ROLE_PERMISSIONS[role]:
        raise AppError(403, "forbidden", "Hodisani ko‘rib chiqish uchun ruxsatingiz yo‘q.")
    e = get_owned(dev.db, m.Event, data.event_id, "Hodisa", org_id=dev.org.id, lock=True)
    old = e.status
    if data.action == "recheck":
        res = reconciliation.reconcile(dev.db, e, org_settings(dev.org).recon_window_minutes)
        msg = res.summary if res else "Bu turdagi hodisa hujjat bilan solishtirilmaydi."
        events.add_history(dev.db, e, "recheck", user_id=r.user_id, note=msg, channel="telegram")
        nt.queue_updates(dev.db, e)
    else:
        # Eski xabardagi tugma boshqa menejer qarorini bekor qilmasin: faqat ko'rinib turgan holat hali amalda bo'lsa bajariladi
        if e.status != data.seen_status or e.status not in events.OPEN_STATUSES:
            text = f"Hodisa #{e.number} holati o‘zgargan: {nt.STATUS_LABEL[e.status]}. " + (
                "Xabar yangilandi, qayta ko‘rib chiqing." if e.status in events.OPEN_STATUSES else "Qarorni faqat saytda o‘zgartirish mumkin.")
            raise AppError(409, "stale", text, {"status": e.status, "url": nt.event_url(e), "can_recheck": e.category == "goods_movement", "text": nt.event_text(e, dev.org.name, nt.lang_of(r, dev.org))})
        to, note = DECISION[data.action]
        events.transition(dev.db, e, to, user_id=r.user_id, note=note, kind=confirmed_kind(e) if to == "confirmed" else None, channel="telegram")
        msg = f"Hodisa #{e.number}: {nt.STATUS_LABEL[e.status]}"
    audit.write(dev.db, org_id=dev.org.id, user_id=r.user_id, actor=f"{r.display_name} ({ROLE_LABELS[role]})", action=f"event.{'recheck' if data.action == 'recheck' else 'status'}", entity_type="event",
                entity_id=e.id, summary=msg, changes={"status": {"eski": old, "yangi": e.status}}, channel="telegram")
    dev.db.commit()
    return {"message": msg, "status": e.status, "url": nt.event_url(e), "can_recheck": e.category == "goods_movement", "text": nt.event_text(e, dev.org.name, nt.lang_of(r, dev.org))}

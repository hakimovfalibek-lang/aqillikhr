"""Telegram outbox. Backend Telegramga o'zi ulanmaydi — xabarlarni mavjud bot yetkazadi."""
import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, or_, select, true
from sqlalchemy.orm import Session

from .. import models as m
from ..config import get_settings
from ..i18n import _ as T, use
from ..orgsettings import org_settings
from ..permissions import ROLE_PERMISSIONS
from ..timeutil import TASHKENT, fmt, local, now

RANK = {"info": 0, "warning": 1, "critical": 2}
GIVE_UP = timedelta(hours=48)  # shuncha vaqt yetkazilmasa, panelda ogohlantirish qoladi va qo‘lda yuboriladi
MAX_WAIT = 300                 # urinishlar orasidagi eng uzoq kutish, soniya
LEASE = timedelta(seconds=90)
SEV_HEAD = {"critical": "🔴 Yuqori ustuvorlik", "warning": "🟠 Tekshiruv kerak", "info": "🔵 Ma’lumot"}
STATUS_LABEL = {"new": "Yangi", "under_review": "Tekshiruvda", "confirmed": "Tasdiqlangan",
                "false_positive": "Noto‘g‘ri signal", "resolved": "Yopilgan"}
RECON_LABEL = {"matched": "Hujjat bilan mos", "mismatch": "Hujjat bilan mos emas", "no_document": "Hujjat topilmadi",
               "manual_review": "Qo‘lda tekshirish kerak", "not_applicable": "Tekshirilmaydi"}


def event_url(ev: m.Event) -> str:
    return f"{get_settings().public_url.rstrip('/')}/hodisalar/{ev.id}"


def lang_of(r: m.TelegramRecipient | None, org: m.Organization) -> str:
    """Menejer tili: hisobida tanlagani, bo'lmasa tashkilotniki."""
    return (r.user.language if r and r.user else None) or org_settings(org).language


RISK = {"critical": "🔴 Yuqori", "warning": "🟠 O‘rta", "info": "🔵 Past"}


def event_text(ev: m.Event, org_name: str, lang: str = "uz", repeats: int = 0) -> str:
    """Telegram xabari menejer tilida: nima bo'ldi, qaysi kamera va zona, aniq vaqt, xavf darajasi, holat."""
    with use(lang):
        rows = [f"{T(SEV_HEAD[ev.severity])} — {T(ev.title)}", f"{T('Hodisa')}: #{ev.number} · {org_name}"]
        rows += [f"{T(k)}: {v}" for k, v in (("Ombor", ev.warehouse.name if ev.warehouse else None), ("Kamera", ev.camera_label), ("Zona", ev.zone)) if v]
        rows += [f"{T('Vaqt')}: {fmt(ev.occurred_at, '%d.%m.%Y %H:%M:%S')}", f"{T('Xavf darajasi')}: {T(RISK[ev.severity])}",
                 f"{T('Tizim xabari' if ev.source == 'system' else 'Kamera xabari')}: {T(ev.description)[:250]}"]
        if ev.rule_hits:
            rows.append(f"{T('Sabab')}: " + "; ".join(T(h["text"]) for h in ev.rule_hits)[:300])
        if ev.recon_status != "not_applicable":
            rows.append(f"{T('1C hujjat')}: {T(RECON_LABEL[ev.recon_status])}")
        if repeats:
            rows.append(f"{T('Takror')}: +{repeats}")
        rows += [f"{T('Holat')}: {T(STATUS_LABEL[ev.status])}", "", T("Kamera, kabel va kompyuterni tekshiring." if ev.category == "camera_error" else
                 "Bu AI signali, aybning isboti emas. Qarorni menejer qabul qiladi.")]
        return "\n".join(rows)[:900]


def recipient_allowed(db: Session, r: m.TelegramRecipient) -> bool:
    """Bog'langan foydalanuvchi a'zoligi/ruxsati yetkazish paytida qayta tekshiriladi."""
    if not r.is_active or r.is_blocked:
        return False
    if r.user_id is None:
        return r.source == "legacy_code"
    role = db.scalar(select(m.Membership.role).join(m.User, m.User.id == m.Membership.user_id)
                     .where(m.Membership.org_id == r.org_id, m.Membership.user_id == r.user_id,
                            m.Membership.is_active, m.User.is_active))
    return role is not None and "events.view" in ROLE_PERMISSIONS[role]


def wants(r: m.TelegramRecipient, ev: m.Event) -> bool:
    """Menejer o'zi tanlagan daraja, kameralar va hodisa turlari."""
    kind = "person_appeared" if ev.category == "person_left" else ev.category
    return RANK[ev.severity] >= RANK[r.min_severity] and (r.camera_ids is None or str(ev.camera_id) in r.camera_ids) and (r.categories is None or kind in r.categories)


def quiet_until(r: m.TelegramRecipient, severity: str, t: datetime) -> datetime | None:
    """Tinch soat ichida bo'lsa, u tugaydigan lahza. Xabar yo'qolmaydi, shu vaqtgacha kutadi."""
    if r.quiet_start is None or severity == "critical" and r.quiet_critical:
        return None
    lt = local(t)
    a, b, x = r.quiet_start, r.quiet_end, lt.time()
    if not (a <= x < b if a < b else x >= a or x < b):
        return None
    end = datetime.combine(lt.date(), b, tzinfo=TASHKENT)
    return end if end > lt else end + timedelta(days=1)


def queue_event(db: Session, org: m.Organization, ev: m.Event) -> int:
    """Hodisa haqidagi xabarlar. Takrorga qarshi pauza: shu odamga shu kamera va shu tur bo'yicha yaqinda xabar ketgan bo'lsa, yangisi yuborilmaydi,
    oldingi xabarda takror soni oshadi. Hodisaning o'zi baribir yoziladi. Darajasi yuqoriroq signal pauzani kutmaydi."""
    N, E, pause, n, held = m.Notification, m.Event, org_settings(org).alert_pause_seconds, 0, 0
    if pause and ev.is_incident:   # bitta kameradan parallel kelgan hodisalar bir-birini ko'rsin
        db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"alert:{org.id}:{ev.camera_id or ev.camera_label}:{ev.category}", 0))))
    for r in db.scalars(select(m.TelegramRecipient).where(m.TelegramRecipient.org_id == org.id, m.TelegramRecipient.is_active)):
        if not wants(r, ev) or not recipient_allowed(db, r):
            continue
        last = db.scalars(select(N).join(E, E.id == N.event_id).where(
            N.recipient_id == r.id, N.kind == "event", N.status.not_in(["cancelled", "failed"]), E.category == ev.category, E.id != ev.id,
            E.camera_id == ev.camera_id if ev.camera_id else E.camera_label == ev.camera_label,
            E.occurred_at > ev.occurred_at - timedelta(seconds=pause), E.occurred_at < ev.occurred_at + timedelta(seconds=pause))
            .order_by(E.occurred_at.desc()).limit(1)).first() if pause else None
        if last and RANK[ev.severity] <= RANK[last.event.severity]:
            last.repeats += 1
            held += 1
            queue_updates(db, last.event)
            continue
        db.add(N(org_id=org.id, event_id=ev.id, recipient_id=r.id, kind="event", dedupe_key=f"event:{ev.id}:{r.id}", body=event_text(ev, org.name, lang_of(r, org)),
                 status="simulated" if org.is_demo else "queued", next_attempt_at=quiet_until(r, ev.severity, now()) or now()))
        n += 1
    if held and not n:
        db.add(m.EventHistory(org_id=ev.org_id, event_id=ev.id, action="alert_held", channel="system", note=f"Takror signal: {pause} soniya ichida shu kameradan shunday xabar yuborilgan."))
    return n


def queue_clip(db: Session, ev: m.Event) -> None:
    """Klip hodisadan bir necha soniya keyin tayyor bo'ladi: ogohlantirish uni kutmaydi, video o'sha xabarga javob bo'lib boradi."""
    N = m.Notification
    for n in db.scalars(select(N).where(N.event_id == ev.id, N.kind == "event", N.status.in_(["queued", "leased", "delivered"]))):
        db.add(N(org_id=ev.org_id, event_id=ev.id, recipient_id=n.recipient_id, kind="clip", dedupe_key=f"clip:{n.id}", body="", next_attempt_at=now()))


def queue_updates(db: Session, ev: m.Event) -> None:
    """Hodisa o'zgardi: ilgari yetkazilgan Telegram xabarlari ham yangi holatni ko'rsatsin. Har xabarga bitta navbat qatori."""
    N, t = m.Notification, now()
    db.flush()
    sent = db.scalars(select(N).where(N.org_id == ev.org_id, N.event_id == ev.id, N.kind == "event", N.status == "delivered", N.telegram_message_id.is_not(None))).all()
    have = {n.dedupe_key: n for n in db.scalars(select(N).where(N.org_id == ev.org_id, N.event_id == ev.id, N.kind == "update"))}
    for n in sent:
        u = have.get(f"update:{n.id}")
        if u is None:
            db.add(N(org_id=ev.org_id, event_id=ev.id, recipient_id=n.recipient_id, kind="update", dedupe_key=f"update:{n.id}", body="", telegram_message_id=n.telegram_message_id, repeats=n.repeats))
        elif u.status != "leased":  # yuborilayotgani finish() da qayta tekshiriladi
            u.repeats = n.repeats
            u.status, u.attempts, u.next_attempt_at, u.created_at, u.last_error = "queued", 0, t, t, None


def lease(db: Session, org_id: uuid.UUID, limit: int, media: bool = True) -> list[m.Notification]:
    """Muddati o'tgan lease qaytariladi. SKIP LOCKED — ikki bot nusxasi bir xabarni olmaydi. media: bot video va Excel yubora oladimi (1.3 va undan yangi)."""
    N, t = m.Notification, now()
    rows = db.scalars(
        select(N).where(N.org_id == org_id, or_((N.status == "queued") & (N.next_attempt_at <= t),
                                                (N.status == "leased") & (N.lease_until < t)), true() if media else N.kind.not_in(["clip", "report_xlsx"]))
        .order_by(N.created_at).limit(limit).with_for_update(skip_locked=True, of=N)).all()
    out, org = [], db.get(m.Organization, org_id)
    for n in rows:
        r = n.recipient
        if n.kind in ("report", "report_xlsx"):
            from .reports import jobs
            ok = jobs.rebuild_body(db, n)
        else:
            ok = r is not None and recipient_allowed(db, r)
        if not ok:
            n.status, n.last_error = "cancelled", "Qabul qiluvchi o‘chirilgan yoki ruxsati yo‘q"
            continue
        if n.kind in ("clip", "report_xlsx"):      # faqat asosiy xabar yetib borgandan keyin
            main = parent(db, n)
            if main is None or main.status in ("failed", "cancelled"):
                n.status, n.last_error = "cancelled", "Asosiy xabar yetkazilmagan"
                continue
            if main.status != "delivered":
                n.next_attempt_at = t + timedelta(seconds=5)
                continue
        elif n.event:  # navbatda turgan paytda holat o'zgargan bo'lishi mumkin
            n.body = event_text(n.event, org.name, lang_of(r, org), n.repeats)
        n.status, n.lease_until, n.attempts = "leased", t + LEASE, n.attempts + 1
        out.append(n)
    db.flush()
    return out


def parent(db: Session, n: m.Notification) -> m.Notification | None:
    """Klip yoki Excel qaysi xabarga javob bo'lib boradi."""
    N = m.Notification
    same = N.event_id == n.event_id if n.event_id else N.report_id == n.report_id
    return db.scalars(select(N).where(N.org_id == n.org_id, same, N.recipient_id == n.recipient_id, N.kind == ("event" if n.event_id else "report"))).first()


def finish(db: Session, n: m.Notification, *, ok: bool, message_id: int | None, error: str | None,
           permanent: bool, retry_after: int | None) -> None:
    t = now()
    if n.status == "delivered":
        return
    integ = get_integration(db, n.org_id, "telegram_bot")
    if ok:
        n.status, n.delivered_at, n.telegram_message_id, n.last_error, n.lease_until = "delivered", t, message_id, None, None
        integ.last_success_at = t
        org = db.get(m.Organization, n.org_id)
        if n.kind in ("event", "update") and n.event and n.body != event_text(n.event, org.name, lang_of(n.recipient, org), n.repeats):  # yuborilayotganda qaror o'zgardi
            queue_updates(db, n.event)
        return
    n.last_error, n.lease_until = (error or "Noma’lum xato")[:300], None
    integ.last_error, integ.last_error_at = n.last_error, t
    if permanent or t - n.created_at > GIVE_UP:
        n.status = "cancelled" if n.kind == "update" else "failed"  # tahrirlanmagan eski xabar "yetkazilmagan" emas
    else:
        n.status = "queued"
        # 10s, 20s, 40s ... 5 daqiqagacha, 48 soat davomida; Telegram retry_after bersa — o'shanga rioya
        n.next_attempt_at = t + timedelta(seconds=max(retry_after or 0, min(MAX_WAIT, 10 * 2 ** min(n.attempts - 1, 9))))


def get_integration(db: Session, org_id: uuid.UUID, kind: str) -> m.Integration:
    q = select(m.Integration).where(m.Integration.org_id == org_id, m.Integration.kind == kind)
    row = db.scalars(q).first()
    if row is None:
        from sqlalchemy.dialects.postgresql import insert
        db.execute(insert(m.Integration).values(id=uuid.uuid4(), org_id=org_id, kind=kind, ok=False, details={})
                   .on_conflict_do_nothing(index_elements=["org_id", "kind"]))
        row = db.scalars(q).one()
    return row


def delivery_stats(db: Session, org_id: uuid.UUID) -> dict[str, int]:
    N = m.Notification
    return dict(db.execute(select(N.status, func.count()).where(N.org_id == org_id, N.kind != "update").group_by(N.status)).tuples().all())

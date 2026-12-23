"""Doimiy navbat, jadval va yetkazish. Hamma holat bazada: server o'chib yonsa ham hech narsa yo'qolmaydi, ikki jarayon bitta ishni olmaydi."""
import logging
import re
import threading
import uuid
from datetime import datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ... import audit, models as m
from ...config import get_settings
from ...db import SessionLocal
from ...errors import AppError
from ...orgsettings import org_settings
from ...timeutil import TASHKENT, day_bounds, local, now
from .. import alerts, finance, notifications
from . import ai, collect, narrate
from .schema import KINDS, RULES, change, show
from .view import FULL, digest, for_member, for_user, telegram, view, visible_kinds

log = logging.getLogger("aqillik")
MAX_TRIES = 5
SETTLE = timedelta(seconds=45)      # kamera kompyuterlaridan oxirgi soniyadagi hodisalar ham yetib kelsin
DEFAULTS = {"daily": {"hour": 20}, "weekly": {"hour": 9, "weekday": 1}, "monthly": {"hour": 9, "month_day": 1}}
CATCH_UP = {"daily": 3, "weekly": 1, "monthly": 1}     # server o'chiq bo'lgan paytda o'tib ketgan hisobotlardan nechtasi tiklanadi
WHO = {"financial": "finance.view", "warehouse": "events.view", "workforce": "attendance.view", "critical": "events.view"}
_wake = threading.Event()


# ---------- jadval ----------
def next_run(s: m.ReportSchedule, after: datetime) -> datetime:
    """`after` dan keyingi eng yaqin vaqt, Toshkent bo'yicha."""
    d, t = local(after).date(), time(s.hour, s.minute)
    at = lambda x: datetime.combine(x, t, tzinfo=TASHKENT)  # noqa: E731
    if s.kind == "daily":
        return at(d) if at(d) > after else at(d + timedelta(days=1))
    if s.kind == "weekly":
        x = d + timedelta(days=(s.weekday - d.isoweekday()) % 7)
        return at(x) if at(x) > after else at(x + timedelta(days=7))
    x = d.replace(day=s.month_day)
    return at(x) if at(x) > after else at(finance.shift_months(x, 1))


def slot_period(kind: str, slot: datetime) -> tuple[datetime, datetime]:
    """Kunlik: tushdan keyin tuzilsa bugun shu paytgacha, ertalab tuzilsa kechagi to'liq kun. Haftalik: oxirgi 7 to'liq kun. Oylik: o'tgan to'liq oy."""
    d = local(slot).date()
    if kind == "daily":
        return (day_bounds(d)[0], slot) if local(slot).hour >= 12 else day_bounds(d - timedelta(days=1))
    if kind == "weekly":
        return day_bounds(d - timedelta(days=7))[0], day_bounds(d)[0]
    first = d.replace(day=1)
    return day_bounds(finance.shift_months(first, -1))[0], day_bounds(first)[0]


def ensure_schedules(db: Session, org_id: uuid.UUID, t: datetime | None = None) -> None:
    have = set(db.scalars(select(m.ReportSchedule.kind).where(m.ReportSchedule.org_id == org_id)))
    for kind, kw in DEFAULTS.items():
        if kind not in have:
            s = m.ReportSchedule(org_id=org_id, kind=kind, **{"minute": 0, "weekday": 1, "month_day": 1, **kw})
            s.next_run_at = next_run(s, t or now())
            db.add(s)
    db.flush()


def tick(db: Session, t: datetime | None = None) -> int:
    """Vaqti kelgan jadvallar uchun navbatga hisobot qo'yadi. O'tib ketganlari ham tiklanadi."""
    t, S, n = t or now(), m.ReportSchedule, 0
    for s in db.scalars(select(S).where(S.enabled, S.next_run_at <= t).order_by(S.next_run_at).limit(200).with_for_update(skip_locked=True)):
        slots, x = [], s.next_run_at
        while x <= t:
            slots.append(x)
            x = next_run(s, x)
        for slot in slots[-CATCH_UP[s.kind]:]:
            a, b = slot_period(s.kind, slot)
            # Kalit davrdan: jadval vaqti o'zgarsa yoki ikki jarayon birga ishlasa ham bitta davrga bitta avtomatik hisobot
            if enqueue(db, s.org_id, s.kind, a, b, trigger="schedule", key=f"{s.kind}:{local(a):%Y-%m-%d}", not_before=slot + SETTLE):
                n += 1
        s.last_run_at, s.next_run_at = t, x
    db.commit()
    return n


def enqueue(db: Session, org_id: uuid.UUID, kind: str, start: datetime, end: datetime, *, trigger: str, key: str, user_id=None, event_id=None, rule=None, notify: bool = True, replaces=None, not_before: datetime | None = None) -> m.Report | None:
    """Bir xil kalitli ikkinchi hisobot yaratilmaydi: None qaytadi."""
    if db.scalar(select(m.Report.id).where(m.Report.org_id == org_id, m.Report.dedupe_key == key)):
        return None
    O = m.Organization
    num, demo = db.execute(update(O).where(O.id == org_id).values(report_counter=O.report_counter + 1).returning(O.report_counter, O.is_demo)).one()
    rid = db.execute(insert(m.Report).values(id=uuid.uuid4(), org_id=org_id, number=num, kind=kind, trigger=trigger, dedupe_key=key, period_start=start, period_end=end, status="queued", attempts=0, suppressed=0, is_demo=demo, notify=notify, created_by=user_id, event_id=event_id, next_attempt_at=not_before or now(),
                                             rule=rule, replaces_id=replaces).on_conflict_do_nothing(index_elements=["org_id", "dedupe_key"]).returning(m.Report.id)).scalar()
    return db.get(m.Report, rid) if rid else None


# ---------- kritik qoidalar ----------
def on_event(db: Session, org: m.Organization, ev: m.Event, notify: bool = True) -> list[m.Report]:
    """Hodisa bilan bitta tranzaksiyada: hodisa saqlansa, hisobot navbati ham saqlanadi. Sabab va kamera bo'yicha takror oralig'i ichida yangisi ochilmaydi."""
    if db.info.get("quiet") or not ev.is_incident or not org.is_demo and ev.occurred_at < now() - timedelta(hours=1):   # uzilishdan keyin kelgan eski hodisalar kechikkan signal bermaydi
        return []
    c, out = org_settings(org), []
    diff = None
    if ev.category == "goods_movement" and ev.recon_status in ("mismatch", "no_document") and ev.object_count is not None:
        cand = next(iter((ev.recon_details or {}).get("candidates", [])), None)
        diff = abs(ev.object_count - Decimal(cand["quantity"])) if cand and ev.recon_status == "mismatch" else ev.object_count
    rule = ("camera" if c.alert_camera else None) if ev.category == "camera_error" else ("zone" if c.alert_zone else None) if ev.category == "zone_breach" else (
        "discrepancy" if diff is not None and c.alert_discrepancy_qty and diff >= c.alert_discrepancy_qty else "critical" if ev.severity == "critical" and c.alert_critical else None)
    E = m.Event
    if rule:
        out.append(_critical(db, org, ev, rule, c.alert_cooldown_minutes, f"critical:{ev.id}", notify))
    if c.alert_safety_count and ev.category in ("zone_breach", *collect.SAFETY):
        n = db.scalar(select(func.count()).select_from(E).where(E.org_id == org.id, E.is_incident, E.camera_id == ev.camera_id, E.category.in_(["zone_breach", *collect.SAFETY]), E.occurred_at.between(ev.occurred_at - timedelta(hours=1), ev.occurred_at)))
        if n >= c.alert_safety_count:
            out.append(_critical(db, org, ev, "safety", max(60, c.alert_cooldown_minutes), f"safety:{ev.id}", True))
    out = [r for r in out if r]
    if out:
        _wake.set()
    return out


def _critical(db: Session, org: m.Organization, ev: m.Event, rule: str, cooldown: int, key: str, notify: bool) -> m.Report | None:
    R = m.Report
    last = db.scalars(select(R).join(m.Event, m.Event.id == R.event_id).where(R.org_id == org.id, R.rule == rule, m.Event.camera_id == ev.camera_id if ev.camera_id else m.Event.camera_label == ev.camera_label, m.Event.occurred_at > ev.occurred_at - timedelta(minutes=cooldown), R.event_id != ev.id)
                      .order_by(R.created_at.desc()).limit(1)).first()
    if last:
        last.suppressed += 1
        return None
    return enqueue(db, org.id, "critical", ev.occurred_at - timedelta(hours=1), ev.occurred_at + timedelta(seconds=1), trigger="event", key=key, event_id=ev.id, rule=rule, notify=notify)


# ---------- tuzish ----------
def lease() -> timedelta:
    """Ishchi o'lib qolsa, shuncha vaqtdan keyin hisobotni boshqasi oladi. AI javobi uzoq kutilishi mumkin."""
    return timedelta(minutes=15 if ai.configured() else 3)


def claim(t: datetime | None = None) -> uuid.UUID | None:
    t, R = t or now(), m.Report
    with SessionLocal() as db:
        r = db.scalars(select(R).where(or_((R.status == "queued") & (R.next_attempt_at <= t), (R.status == "generating") & (R.lease_until < t))).order_by(R.kind != "critical", R.next_attempt_at).limit(1).with_for_update(skip_locked=True, of=R)).first()
        if r is None:
            return None
        r.status, r.lease_until, r.attempts = "generating", t + lease(), r.attempts + 1
        db.commit()
        return r.id


def scopes(db: Session, org_id: uuid.UUID) -> list[tuple[uuid.UUID, ...]]:
    """Kimdir biriktirilgan bo'linmalar to'plami: har biri uchun yig'indi alohida, aniq hisoblanadi."""
    out = set()
    for x in db.scalars(select(m.Membership).where(m.Membership.org_id == org_id, m.Membership.is_active)):
        a = for_member(x)
        if a and a.units:
            out.add(tuple(uuid.UUID(u) for u in a.units))
    return list(out)


def compute(db: Session, r: m.Report) -> tuple[dict, set[str]]:
    org, sc = db.get(m.Organization, r.org_id), scopes(db, r.org_id)
    data = collect.collect(db, org, r.kind, r.period_start, r.period_end, sc, r.event)
    data["rule"] = r.rule
    return data, {"all", *("+".join(str(u) for u in sorted(s, key=str)) for s in sc)}


def languages(db: Session, org: m.Organization) -> tuple[str, ...]:
    """Hisobot o'quvchilari tanlagan tillar. AI faqat shu tillarda yozadi."""
    std = org_settings(org).language
    got = {x.user.language or std for x in db.scalars(select(m.Membership).where(m.Membership.org_id == org.id, m.Membership.is_active)) if for_member(x)}
    return ("uz", *sorted((got | {std}) - {"uz"}))


def store(db: Session, r: m.Report, data: dict, story: dict, t: datetime) -> None:
    r.data, r.narrative, r.digest, r.generated_at, r.validated_at, r.status, r.last_error, r.lease_until = data, story, digest(data, story), t, t, "validated", None, None
    db.flush()
    deliver(db, r)


def process(rid: uuid.UUID) -> str:
    """Yig'ish (bitta barqaror surat) → izoh (bazasiz) → saqlash → yetkazish. Xato bo'lsa keyinroq qayta urinadi."""
    try:
        with SessionLocal() as db:
            db.connection(execution_options={"isolation_level": "REPEATABLE READ"})    # hisob davomida yozuvlar o'zgarsa ham sonlar bir-biriga mos
            r = db.get(m.Report, rid)
            data, seen = compute(db, r)
            org = db.get(m.Organization, r.org_id)
            kind, use = r.kind, ai.configured() and org_settings(org).ai_external
            langs = languages(db, org) if use else ("uz",)
        story = narrate.build(kind, data, seen, use, langs)
        check_numbers(data, story)
    except Exception as e:  # noqa: BLE001 (navbat xatosi serverni to'xtatmasin, hisobot qayta uriniladi)
        return _failed(rid, e)
    with SessionLocal() as db:
        r = db.scalars(select(m.Report).where(m.Report.id == rid).with_for_update(of=m.Report)).one()
        if r.digest is None:
            store(db, r, data, story, now())
            audit.write(db, org_id=r.org_id, user_id=r.created_by, actor=r.creator.full_name if r.creator else "Aqillik AI", action="report.generate", entity_type="report", entity_id=r.id, summary=f"H-{r.number:05d} tuzildi: {KINDS[r.kind]}, {data['period']['label']}", channel="system")
        db.commit()
        return r.status


def check_numbers(data: dict, story: dict) -> None:
    """Oxirgi to'siq: tayyor matndagi har bir raqam shu doiraning ko'rsatkichlarida bor bo'lishi kerak."""
    num = re.compile(r"\d[\d\u00a0]*(?:,\d+)?")
    fixed = " ".join([data["period"]["label"], data["previous"]["label"], *(u["name"] for u in data["units"]), *(c["name"] for c in data["cameras"]), *(e["title"] + " " + e["camera"] for e in data["events"]), str(data.get("event", {}).get("title")), str(data.get("event", {}).get("place")), str(data.get("event", {}).get("recon_summary")), str(data.get("event", {}).get("camera"))])
    for sk, secs in story.items():
        ok = set(num.findall(fixed))
        for k, x in data["scopes"][sk]["metrics"].items():
            ok |= set(num.findall(show(k, x["value"])))
            if c := change(k, x):
                ok |= set(num.findall(show(k, x["previous"]) + " " + c["abs_text"] + " " + (c["pct_text"] or "")))
        for s in [*secs, *(x for s in secs for x in (s.get("langs") or {}).values())]:
            for t in [x["text"] for part in ("summary", "observations", "recommendations") for x in s[part]]:
                if extra := set(num.findall(t)) - ok:
                    raise collect.SourceMismatch(f"Matnda manbada yo‘q raqam: {sorted(extra)}")
    data["checks"].append({"name": "Matndagi raqamlar", "ok": True})


def _failed(rid: uuid.UUID, e: Exception) -> str:
    text = f"Hisob mos kelmadi: {e}" if isinstance(e, collect.SourceMismatch) else f"Kutilmagan xato: {type(e).__name__}"
    log.exception("report %s", rid) if not isinstance(e, collect.SourceMismatch) else log.error("report %s: %s", rid, text)
    with SessionLocal() as db:
        r = db.scalars(select(m.Report).where(m.Report.id == rid).with_for_update(of=m.Report)).one()
        r.last_error, r.lease_until = text[:500], None
        if r.attempts >= MAX_TRIES:
            r.status = "failed"
            alerts.push(db, db.get(m.Organization, r.org_id), "report", "warning", f"Hisobot tuzilmadi: {KINDS[r.kind]}", text[:300], f"/ai-hisobotlar/{r.id}", "reports.manage", f"report-failed:{r.id}")
        else:
            r.status, r.next_attempt_at = "queued", now() + timedelta(seconds=30 * 2 ** (r.attempts - 1))
        db.commit()
        return r.status


# ---------- yetkazish ----------
def _row(db: Session, r: m.Report, channel: str, status: str, user_id=None, detail: str | None = None, notification_id=None) -> m.ReportDelivery:
    D = m.ReportDelivery
    x = db.scalars(select(D).where(D.report_id == r.id, D.channel == channel, D.user_id == user_id if user_id else D.user_id.is_(None))).first()
    if x is None:
        x = D(org_id=r.org_id, report_id=r.id, channel=channel, user_id=user_id, status=status, detail=detail, notification_id=notification_id, attempts=1)
        db.add(x)
    else:
        x.status, x.detail, x.attempts, x.updated_at = status, detail, x.attempts + 1, now()
        x.notification_id = notification_id or x.notification_id
    db.flush()
    return x


def render_file(db: Session, r: m.Report, channel: str) -> m.ReportDelivery:
    """Fayl har yuklashda ruxsatga qarab yangidan chiziladi. Bu yerda u chiqishi sinab ko'riladi va holati yoziladi."""
    from . import pdf, xlsx
    try:
        size = len((pdf.build if channel == "pdf" else xlsx.build)(view(r, FULL)))
        return _row(db, r, channel, "generated", detail=f"{size // 1024 or 1} KB")
    except Exception as e:  # noqa: BLE001 (bir kanal xatosi boshqalarini to'xtatmaydi)
        log.exception("report %s %s", r.id, channel)
        return _row(db, r, channel, "failed", detail=f"Fayl chizilmadi: {type(e).__name__}")


def deliver(db: Session, r: m.Report) -> None:
    org = db.get(m.Organization, r.org_id)
    _row(db, r, "website", "published")
    for ch in ("pdf", "xlsx"):
        render_file(db, r, ch)
    if r.kind != "critical" or r.rule == "safety":     # bitta hodisaning bildirishnomasi hodisaning o'zida bor
        alerts.push(db, org, "report", "warning" if r.kind == "critical" else "info", f"{'Kritik' if r.kind == 'critical' else 'Yangi'} hisobot: {RULES['safety'] if r.kind == 'critical' else KINDS[r.kind]}", r.data["period"]["label"], f"/ai-hisobotlar/{r.id}", WHO.get(r.kind, "reports.view"), f"report:{r.id}")
    if r.notify:
        send_telegram(db, org, r)


def send_telegram(db: Session, org: m.Organization, r: m.Report) -> None:
    """Har kishiga o'z roli bo'yicha matn. Rol va ruxsat bot xabarni olayotgan paytda yana tekshiriladi."""
    N, T = m.Notification, m.TelegramRecipient
    s = db.scalars(select(m.ReportSchedule).where(m.ReportSchedule.org_id == org.id, m.ReportSchedule.kind == r.kind)).first()
    if s is not None and r.trigger == "schedule" and not s.telegram:
        return
    for x in db.scalars(select(m.Membership).where(m.Membership.org_id == org.id, m.Membership.is_active)):
        a = for_member(x)
        if a is None or not set(a.groups) & set(r.data["groups"]) or r.kind not in visible_kinds(a) or x.report_kinds is not None and r.kind not in x.report_kinds:
            continue
        if r.kind == "critical" and a.units and not set(a.units) & set(r.data["event"]["units"]):
            continue
        if org.is_demo:
            _row(db, r, "telegram", "simulated", x.user_id, "Demo: xabar yuborilmaydi, faqat ko‘rinishi bor")
            continue
        chats = list(db.scalars(select(T).where(T.org_id == org.id, T.user_id == x.user_id, T.is_active, T.is_blocked.is_(False))))
        if not chats:
            _row(db, r, "telegram", "not_linked", x.user_id, "Telegram ulanmagan")
            continue
        chats = [c for c in chats if c.reports]        # AI hisobotlarni o'zi o'chirib qo'ygan
        if not chats:
            continue
        if r.event_id and r.kind == "critical":
            chats = [c for c in chats if notifications.wants(c, r.event)]    # odam tanlagan daraja, kamera va turlar
            if not chats:
                continue
        if r.event_id and r.rule != "safety":          # shu hodisaning o'z xabari (rasm va tugmalar bilan) navbatda: ikkinchisi yuborilmaydi
            n = db.scalars(select(N).where(N.event_id == r.event_id, N.kind == "event", N.recipient_id.in_([c.id for c in chats]))).first()
            if n:
                _row(db, r, "telegram", "queued", x.user_id, "Hodisaning o‘z xabari orqali", n.id)
                continue
            if db.scalar(select(m.EventHistory.id).where(m.EventHistory.event_id == r.event_id, m.EventHistory.action == "alert_held")):
                continue                           # takror signal: xabar pauza sababli ataylab yuborilmagan
        lang = notifications.lang_of(chats[0], org)
        for c in chats[:1]:
            nid = db.execute(insert(N).values(id=uuid.uuid4(), org_id=org.id, report_id=r.id, recipient_id=c.id, kind="report", dedupe_key=f"report:{r.id}:{c.id}", body=telegram(view(r, a, lang), lang=lang), status="queued", attempts=0, next_attempt_at=notifications.quiet_until(c, "critical" if r.kind == "critical" else "info", now()) or now())
                             .on_conflict_do_nothing(index_elements=["org_id", "dedupe_key"]).returning(N.id)).scalar()
            if nid:
                _row(db, r, "telegram", "queued", x.user_id, None, nid)
                if s is not None and s.attach_xlsx:
                    db.execute(insert(N).values(id=uuid.uuid4(), org_id=org.id, report_id=r.id, recipient_id=c.id, kind="report_xlsx", dedupe_key=f"report-xlsx:{r.id}:{c.id}", body="", status="queued", attempts=0)
                               .on_conflict_do_nothing(index_elements=["org_id", "dedupe_key"]))


def delivery_state(x: m.ReportDelivery) -> tuple[str, str | None]:
    """Telegram holati bot navbatidan olinadi: ikki joyda ikki xil holat bo'lmaydi."""
    n = x.notification
    if x.channel != "telegram" or n is None:
        return x.status, x.detail
    st = {"queued": "queued", "leased": "queued", "delivered": "delivered", "failed": "failed", "cancelled": "cancelled", "simulated": "simulated"}[n.status]
    return st, (n.last_error if st in ("failed", "cancelled") or st == "queued" and n.last_error else x.detail)


def retry(db: Session, r: m.Report, x: m.ReportDelivery) -> None:
    if x.channel in ("pdf", "xlsx"):
        render_file(db, r, x.channel)
    elif x.notification and x.notification.status in ("failed", "cancelled"):
        n = x.notification
        n.status, n.attempts, n.next_attempt_at, n.created_at, n.last_error = "queued", 0, now(), now(), None
        x.attempts, x.status, x.updated_at = x.attempts + 1, "queued", now()
    elif x.status == "not_linked":
        send_telegram(db, db.get(m.Organization, r.org_id), r)


# ---------- fon ishchisi ----------
def run_due(limit: int = 50) -> int:
    n = 0
    while n < limit and (rid := claim()):
        process(rid)
        n += 1
    return n


def kick() -> None:
    _wake.set()


def start(stop: threading.Event) -> None:
    def loop() -> None:
        _wake.wait(5)
        while not stop.is_set():
            _wake.clear()
            try:
                with SessionLocal() as db:
                    tick(db)
                run_due()
            except Exception:  # noqa: BLE001 (keyingi aylanishda davom etadi)
                log.exception("report worker")
            _wake.wait(5)
    if get_settings().report_worker:
        threading.Thread(target=loop, daemon=True, name="reports").start()



def rebuild_body(db: Session, n: m.Notification) -> bool:
    """Bot xabarni olayotgan lahzada: rol yoki ruxsat o'zgargan bo'lsa matn ham o'zgaradi, ruxsat olingan bo'lsa yuborilmaydi."""
    v = for_recipient(db, n)
    if v is None:
        return False
    n.body = telegram(v, lang=notifications.lang_of(n.recipient, db.get(m.Organization, n.org_id)))
    return True


def for_recipient(db: Session, n: m.Notification) -> dict | None:
    c, r = n.recipient, db.get(m.Report, n.report_id)
    a = for_user(db, n.org_id, c.user_id) if c and c.user_id and c.is_active and not c.is_blocked else None
    if a is None or r is None or r.digest is None:
        return None
    try:
        return view(r, a, notifications.lang_of(c, db.get(m.Organization, n.org_id)))
    except AppError:
        return None


def wants_pdf(db: Session, r: m.Report) -> bool:
    s = db.scalars(select(m.ReportSchedule).where(m.ReportSchedule.org_id == r.org_id, m.ReportSchedule.kind == r.kind)).first()
    return r.kind != "critical" and (s is None or s.attach_pdf)

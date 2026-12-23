"""Bosh sahifa ko'rsatkichlari. Har bir son bazadan hisoblanadi; ma'lumot bo'lmasa — 0 yoki null."""
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import and_, func, literal_column, select

from .. import models as m
from ..config import get_settings
from ..deps import Ctx
from ..timeutil import TASHKENT, day_bounds, local, now, today
from . import attendance, events, finance, live, payroll
from .notifications import STATUS_LABEL


def camera_state(c: m.Camera) -> str:
    """Faqat haqiqiy heartbeat asosida: never | offline | error | online."""
    if c.last_heartbeat_at is None:
        return "never"
    if now() - c.last_heartbeat_at > timedelta(seconds=get_settings().camera_online_seconds):
        return "offline"
    return "online" if c.capture_ok else "error"


def camera_mode(c: m.Camera, state: str) -> str:
    """Manba belgisi. LIVE faqat kadr hozir haqiqatan kelayotgan bo'lsa; kamera yozuvi borligi yetarli emas."""
    if c.source == "demo":
        return "demo"
    if state != "online":
        return "not_configured" if state == "never" else "offline"
    return "live" if live.streaming(c.id) else "connecting"


def _present(db, org_id) -> dict:
    """Bugungi davomat: faol xodimlardan kim keldi, kim hali kelmagan. Smenasi hali boshlanmagan yoki dam olish kunidagi xodim "kelmagan" emas."""
    A, t = m.AttendanceRecord, local(now())
    came = set(db.scalars(select(A.employee_id).where(A.org_id == org_id, A.work_date == t.date(), A.verification != "rejected")))
    absent = waiting = 0
    for e in db.scalars(select(m.Employee).where(m.Employee.org_id == org_id, m.Employee.status == "active")):
        if e.id in came or e.shift is None or t.isoweekday() not in e.shift.work_days or e.hired_on and e.hired_on > t.date():
            continue
        start = datetime.combine(t.date(), e.shift.start_time, tzinfo=TASHKENT) + timedelta(minutes=e.shift.grace_minutes)
        absent, waiting = absent + (t >= start), waiting + (t < start)
    return {"absent": absent, "waiting": waiting}


def _highlights(ctx: Ctx) -> list[dict]:
    """Oxirgi muhim kamera ogohlantirishlari, kadri bilan (kadr faqat dalil ko'rish ruxsati borlarga)."""
    from . import monitoring  # doira importdan qochish
    E, see = m.Event, ctx.can("evidence.view")
    rows = ctx.db.scalars(select(E).where(E.org_id == ctx.org.id, E.is_incident, E.severity.in_(["warning", "critical"])).order_by(E.occurred_at.desc()).limit(5))
    return [monitoring.event_card(e) | ({} if see else {"media": None, "image_id": None}) for e in rows]


def _month_pay(ctx: Ctx) -> dict:
    """Joriy oyning kunbay fondi: tasdiqlangan ish kunlari × kunlik stavka (bonus va ushlanmasiz)."""
    emps = list(ctx.db.scalars(select(m.Employee).where(m.Employee.org_id == ctx.org.id, m.Employee.status != "terminated")))
    xs = payroll.month_summary(ctx.db, ctx.org, emps, today()).values()
    return {"month": f"{today():%Y-%m}", "total": sum((x["base"] for x in xs), Decimal(0)), "days": payroll.tidy(sum((x["days_worked"] for x in xs), Decimal(0))), "pending_days": payroll.tidy(sum((x["pending_days"] for x in xs), Decimal(0))),
            "no_rate": sum(x["missing_rate"] for x in xs)}


def build(ctx: Ctx) -> dict:
    db, org_id = ctx.db, ctx.org.id
    out: dict = {"generated_at": now(), "is_demo": ctx.org.is_demo}
    d0, d1 = day_bounds(today())

    if ctx.can("employees.view"):
        out["employees"] = {"total": db.scalar(select(func.count()).select_from(m.Employee).where(m.Employee.org_id == org_id, m.Employee.status != "terminated"))}
    if ctx.can("attendance.view"):
        A = m.AttendanceRecord
        duty = attendance.on_duty(db, org_id, None, now())
        base = (A.org_id == org_id, A.work_date == today(), A.verification != "rejected")
        out["attendance"] = {
            "working_now": len({a.employee_id for a in duty}),
            "today": db.scalar(select(func.count(func.distinct(A.employee_id))).where(*base)),
            "late": db.scalar(select(func.count(func.distinct(A.employee_id))).where(*base, A.late_minutes > 0)),
            **_present(db, org_id),
            "pending": db.scalar(select(func.count()).select_from(A).where(A.org_id == org_id, A.verification == "pending")),
            "on_duty": [{"id": a.employee_id, "name": a.employee.full_name, "position": a.employee.position, "since": a.check_in_at,
                         "late_minutes": a.late_minutes} for a in duty[:8]],
        }
    if ctx.can("cameras.view"):
        cams = list(db.scalars(select(m.Camera).where(m.Camera.org_id == org_id, m.Camera.is_active).order_by(m.Camera.code)))
        states = ["demo" if c.source == "demo" else camera_state(c) for c in cams]
        out["cameras"] = {
            "total": len(cams), "online": states.count("online"), "failures": states.count("error") + states.count("offline"),
            "never": states.count("never"), "demo": states.count("demo"),
            "items": [{"id": c.id, "name": c.name, "code": c.code, "zone": c.zone, "state": s, "last_heartbeat_at": c.last_heartbeat_at,
                       "last_error": c.last_error if s == "error" else None, "mode": camera_mode(c, s),
                       "video": c.source == "demo" or c.snapshot_at is not None, "detection": [k for k, on in (("person", c.detect_person), ("vehicle", c.detect_vehicle), ("zone", any(z.is_active for z in c.zones))) if on]}
                      for c, s in zip(cams, states)][:8],
        }
    if ctx.can("events.view"):
        E = m.Event
        inc = and_(E.org_id == org_id, E.is_incident)
        open_ = E.status.in_(events.OPEN_STATUSES)
        day = func.date(func.timezone(literal_column("'Asia/Tashkent'"), E.occurred_at))
        by_day = {d: (n, c) for d, n, c in db.execute(
            select(day, func.count(), func.count().filter(E.severity == "critical")).where(inc, E.occurred_at >= d0 - timedelta(days=13)).group_by(day))}
        days = [today() - timedelta(days=i) for i in range(13, -1, -1)]
        out["incidents"] = {
            "total": db.scalar(select(func.count()).select_from(E).where(inc)),
            "today": db.scalar(select(func.count()).select_from(E).where(inc, E.occurred_at >= d0, E.occurred_at < d1)),
            "unresolved": db.scalar(select(func.count()).select_from(E).where(inc, open_)),
            "critical_open": db.scalar(select(func.count()).select_from(E).where(inc, open_, E.severity == "critical")),
            "confirmed_discrepancies": db.scalar(select(func.count()).select_from(E).where(inc, E.confirmed_kind == "inventory_discrepancy")),
            "trend": [{"date": d, "total": by_day.get(d, (0, 0))[0], "critical": by_day.get(d, (0, 0))[1]} for d in days],
            "highlights": _highlights(ctx),
            "recent": [{"id": e.id, "number": e.number, "title": e.title, "severity": e.severity, "status": e.status,
                        "camera": e.camera_label, "occurred_at": e.occurred_at} for e in
                       db.scalars(select(E).where(inc).order_by(E.occurred_at.desc()).limit(6))],
        }
        # Smena tasmasi: ombor ish vaqti va bugungi barcha hodisalar
        W = m.Warehouse
        wday = today().isoweekday()
        out["day"] = {
            "warehouses": [{"id": w.id, "name": w.name, "work_start": w.work_start, "work_end": w.work_end, "open_today": wday in w.work_days}
                           for w in db.scalars(select(W).where(W.org_id == org_id, W.is_active).order_by(W.name).limit(6))],
            "events": [{"id": i, "number": n, "at": at, "severity": sev, "title": t, "warehouse_id": w} for i, n, at, sev, t, w in
                       db.execute(select(E.id, E.number, E.occurred_at, E.severity, E.title, E.warehouse_id)
                                  .where(E.org_id == org_id, E.occurred_at >= d0, E.occurred_at < d1).order_by(E.occurred_at.desc()).limit(300))],
        }
    if ctx.can("documents.view"):
        D, L = m.InventoryDocument, m.DocumentLine
        out["movements"] = [
            {"document_id": d.id, "doc_type": d.doc_type, "number": d.number, "doc_date": d.doc_date, "product": ln.product_name,
             "quantity": ln.quantity, "unit": ln.unit, "warehouse": w}
            for ln, d, w in db.execute(select(L, D, m.Warehouse.name).join(D, D.id == L.document_id)
                                       .outerjoin(m.Warehouse, m.Warehouse.id == D.warehouse_id)
                                       .where(D.org_id == org_id, D.status == "posted").order_by(D.doc_date.desc(), L.line_no).limit(6))]
    if ctx.can("payroll.view"):
        P = m.PayrollPeriod
        p = db.scalars(select(P).where(P.org_id == org_id).order_by(P.end_date.desc()).limit(1)).first()
        out["payroll"] = None if p is None else {
            "id": p.id, "name": p.name, "status": p.status, "employees": len(p.records),
            "total": sum((r.total_amount for r in p.records), Decimal(0)), "calculated_at": p.calculated_at,
        }
        out["month_pay"] = _month_pay(ctx)
    if ctx.can("finance.view") and ctx.org.is_demo:
        out["finance"] = finance.summary(db, ctx.org)
    if ctx.can("events.view"):
        from . import monitoring  # doira importdan qochish
        E, H = m.Event, m.EventHistory
        c = monitoring.counts(ctx, d0, d1)
        out["surveillance"] = {k: c[k]["value"] for k in ("people", "vehicles", "zone", "safety")}
        # 24 soatlik tasma: kamera hodisalari, davomat va menejer qarorlari
        line = [{"kind": e.category, "at": e.occurred_at, "title": e.title, "severity": e.severity, "event_id": e.id, "camera": e.camera_label, "simulated": e.is_simulated}
                for e in db.scalars(select(E).where(E.org_id == org_id, E.occurred_at >= d0, E.occurred_at < d1, E.category != "person_left").order_by(E.occurred_at.desc()).limit(300))]
        acts = db.execute(select(H, E.number, E.title).join(E, E.id == H.event_id).where(H.org_id == org_id, H.action.in_(["status", "note", "assigned"]), H.user_id.is_not(None)).order_by(H.id.desc()).limit(40)).all()
        line += [{"kind": "decision", "at": h.created_at, "title": f"№{n}: {STATUS_LABEL[h.to_status] if h.action == 'status' else 'izoh'}", "severity": "info", "event_id": h.event_id, "camera": h.user.full_name if h.user else None, "simulated": False}
                 for h, n, _ in acts if d0 <= h.created_at < d1 and h.action != "assigned"]
        if ctx.can("attendance.view"):
            A = m.AttendanceRecord
            for a in db.scalars(select(A).where(A.org_id == org_id, A.work_date == today(), A.verification != "rejected")):
                line.append({"kind": "check_in", "at": a.check_in_at, "title": f"{a.employee.full_name} keldi", "severity": "warning" if a.late_minutes else "info", "event_id": None, "camera": None, "simulated": False})
                if a.check_out_at:
                    line.append({"kind": "check_out", "at": a.check_out_at, "title": f"{a.employee.full_name} ketdi", "severity": "info", "event_id": None, "camera": None, "simulated": False})
        out["timeline"] = sorted(line, key=lambda x: x["at"])
        out["actions"] = [{"id": h.id, "event_id": h.event_id, "number": n, "title": t, "action": h.action, "to": h.to_status, "note": h.note, "user": h.user.full_name if h.user else None, "at": h.created_at} for h, n, t in acts[:6]]
        out["recon"] = dict(db.execute(select(E.recon_status, func.count()).where(E.org_id == org_id, E.category == "goods_movement", E.occurred_at >= d0 - timedelta(days=30)).group_by(E.recon_status)).tuples().all())
    if ctx.can("attendance.view"):
        A = m.AttendanceRecord
        out["attendance"]["missing_checkout"] = db.scalar(select(func.count()).select_from(A).where(A.org_id == org_id, A.check_out_at.is_(None), A.verification != "rejected", A.check_in_at < now() - attendance.MAX_SHIFT))
    out["alerts"] = {"failed_notifications": 0, "delayed_notifications": 0, "bot": None, "rejected_events": 0}
    if ctx.can("integrations.view") and not ctx.org.is_demo:
        N, I, t = m.Notification, m.Integration, now()
        mine = (N.org_id == org_id, N.kind != "update")
        bot = db.scalars(select(I).where(I.org_id == org_id, I.kind == "telegram_bot")).first()
        out["alerts"] = {
            "failed_notifications": db.scalar(select(func.count()).select_from(N).where(*mine, N.status == "failed", N.created_at >= t - timedelta(days=7))),
            "delayed_notifications": db.scalar(select(func.count()).select_from(N).where(*mine, N.status.in_(["queued", "leased"]), N.created_at < t - timedelta(minutes=5))),
            # Bot biror marta ulangan bo'lsa-yu hozir jim bo'lsa, Telegramga hech narsa bormaydi: buni faqat sayt ayta oladi
            "bot": None if bot is None or bot.last_seen_at is None else
                   "offline" if t - bot.last_seen_at > timedelta(seconds=get_settings().bot_online_seconds) else None if bot.ok else "telegram_error",
            "rejected_events": (bot.details or {}).get("rejected") or 0 if bot else 0,
        }
    return out

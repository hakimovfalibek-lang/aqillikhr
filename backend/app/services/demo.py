"""Demo tashkilot: taqdimot uchun namunaviy yozuvlar. Real tashkilotga hech qachon yozilmaydi.

Odam, transport va zona hodisalari — demo videodagi HAQIQIY model natijasi (services/demo_media.py).
PPE va yiqilish — SIMULYATSIYA: hech qanday model tahlil qilmagan, is_simulated=true.
Tovar miqdori — namunaviy skaner ma'lumoti: kamera qutilarni sanamaydi.
"""
import random
import shutil
import uuid
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.orm import Session

from .. import models as m
from ..errors import AppError, not_found
from ..orgsettings import OrgSettings, org_settings
from ..timeutil import TASHKENT, fmt, local, now, today
from . import alerts, attendance, demo_media, events, finance, payroll, storage
from .reports import jobs, narrate

STAFF = [  # to'qima shaxslar; oxirgisi: million va undan katta bo'lsa oylik maosh, aks holda kunlik stavka
    ("X-001", "Alisher Karimov", "Ombor mudiri", 5_600_000), ("X-002", "Jasur Toshmatov", "Yuklovchi", 176_000), ("X-003", "Dilshod Rustamov", "Ombor operatori", 200_000),
    ("X-004", "Sardorbek Alimov", "Katta nazoratchi", 6_000_000), ("X-005", "Madina Aliyeva", "Qadoqlovchi", 160_000), ("X-006", "Nodira Yusupova", "Hisob-kitob operatori", 4_800_000),
    ("X-007", "Bekzod Raximov", "Haydovchi-ekspeditor", 208_000), ("X-008", "Otabek Nazarov", "Tungi qorovul", 168_000),
]
CAMS = [  # kod, nom, zona, turi, video, ombor
    ("CAM-01", "Asosiy zal", "Saqlash zali, belgilangan hududlar", "storage", "zal", 0), ("CAM-02", "Tokchalar yo‘lagi", "A qatori, idish-tovoq", "storage", "yolak", 0),
    ("CAM-03", "Yuklash hovlisi", "Chiqish darvozasi oldi", "loading", "hovli", 1), ("CAM-04", "Kirish koridori", "Nazorat punkti", "entrance", "koridor", 0),
]
ZONES = {  # video kadridagi haqiqiy chiziqlarga mos
    "zal": [("Xavfli hudud", [[0.02, 0.30], [0.33, 0.62], [0.24, 0.98], [0.0, 0.98]], ["person"], "critical")],
    "yolak": [("Mo‘rt tovar oldi", [[0.62, 0.30], [0.80, 0.30], [0.93, 0.99], [0.60, 0.99]], ["person"], "warning")],
    "hovli": [("Yuk mashinasi yo‘li", [[0.04, 0.50], [0.62, 0.42], [0.80, 0.99], [0.04, 0.99]], ["person", "vehicle"], "critical")],
    "koridor": [],
}
# Simulyatsiya: matn, toifa va qaysi haqiqiy odam qutisi ustida ko'rsatilishi (video, soniya, trek)
SCENARIOS = {
    "ppe_helmet": ("ppe_violation", "Kaska kiyilmagan", "Xodim boshida himoya kaskasi ko‘rinmayapti", ("yolak", 6.0, 2)),
    "ppe_vest": ("ppe_violation", "Himoya jileti yo‘q", "Xodim yorqin himoya jiletisiz yuribdi", ("yolak", 22.0, 3)),
    "ppe_gear": ("ppe_violation", "Himoya vositalari to‘liq emas", "Kaska va jilet birga yo‘q", ("yolak", 24.0, 6)),
    "fall": ("fall_detected", "Odam yiqildi", "Xodim yerda harakatsiz yotgan bo‘lishi mumkin", ("yolak", 14.0, 3)),
    "posture": ("fall_detected", "G‘ayrioddiy holat", "Xodim uzoq vaqt egilgan holatda", ("yolak", 17.0, 3)),
}
VALUE = {"Q-10": 45_000, "Q-22": 62_000, "Q-31": 180_000, "Q-77": 240_000}   # namunaviy birlik qiymati, so'm
WORKSHOPS = ("Qadoqlash sexi", "Karton quti sexi")
UNIT_OF = ("A", "B", "Karton quti sexi", "A", "Qadoqlash sexi", None, "B", "A")   # xodimning bo'linmasi; None = umumiy xarajat
GOODS_AT = 11.0   # hovli videosida mashina yuklash joyida turgan lahza
MONTHS = ("Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun", "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr")


def only_demo(org: m.Organization) -> None:
    if not org.is_demo:
        raise AppError(403, "not_demo", "Simulyatsiya faqat demo tashkilotda mavjud.")


def camera(db: Session, org: m.Organization, media: str) -> m.Camera:
    c = db.scalars(select(m.Camera).where(m.Camera.org_id == org.id, m.Camera.demo_media == media)).first()
    if c is None:
        raise AppError(409, "demo_outdated", "Demo ma’lumotlari eski. “Demoni tiklash” tugmasini bosing.")
    return c


def cue_event(db: Session, org: m.Organization, cam: m.Camera, cue: dict, at: datetime, key: str) -> tuple[m.Event, bool]:
    """Demo videodagi haqiqiy aniqlashdan hodisa. Qutilar va soniya bitta kadrdan olinadi."""
    boxes = demo_media.boxes_at(cam, cue["t"])
    obj = events.OBJECTS[cue["object"]]
    if cue["type"] == "zone":
        act = "kirdi" if cue["direction"] == "enter" else "chiqdi"
        kw = {"category": "zone_breach", "text": f"{obj} “{cue['zone']}” zonasi{'ga' if act == 'kirdi' else 'dan'} {act}", "zone_id": uuid.UUID(cue["zone_id"]),
              "title": f"{'Odam' if cue['object'] == 'person' else 'Transport'} taqiqlangan zona{'ga kirdi' if act == 'kirdi' else 'dan chiqdi'}"}
    elif cue["type"] == "vehicle":
        kw = {"category": "vehicle_detected", "text": f"{obj} aniqlandi"}
    else:
        n = sum(b["label"] == "person" for b in boxes)
        kw = {"category": "person_appeared", "text": f"Odam paydo bo'ldi ({max(n, 1)} kishi)"}
    ev, dup, _ = events.ingest(db, org, camera_ref=cam.code, occurred_at=at, key=key, source="demo", ai_confidence=Decimal(str(cue["confidence"])), ai_model=demo_media.tracks(cam.demo_media)["model"],
                               object_type=cue["object"], track_id=cue["track"], detections=boxes, media=(cam.demo_media, cue["t"]), **kw)
    return ev, dup


def play_cue(db: Session, org: m.Organization, cam: m.Camera, cue_id: str, session: str) -> tuple[m.Event, bool]:
    only_demo(org)
    if cam.source != "demo":
        raise AppError(409, "not_demo_camera", "Bu kamera demo manbada emas.")
    cue = next((c for c in demo_media.cues(cam) if c["id"] == cue_id), None)
    if cue is None:   # brauzer aytgani yetarli emas: hodisa joriy zona va haqiqiy qutidan qayta hisoblanadi
        raise not_found("Bunday aniqlash bu videoda yo‘q")
    return cue_event(db, org, cam, cue, now(), f"demo:{session}:{cam.id}:{cue_id}")


def safety_event(db: Session, org: m.Organization, name: str, at: datetime) -> m.Event:
    category, title, text, (media, t, track) = SCENARIOS[name]
    cam = camera(db, org, media)
    fr = demo_media.tracks(media)["frames"][round(t * demo_media.tracks(media)["fps"])]
    box = next((b for b in fr if b[0] == track), None) or max(fr, key=lambda b: b[5] * b[6])
    ev, _, _ = events.ingest(db, org, camera_ref=cam.code, text=f"DEMO — simulyatsiya. {text}.", occurred_at=at, key=f"demo:{uuid.uuid4()}", source="demo", category=category, title=title,
                             track_id=box[0], detections=[{"track": box[0], "label": category, "confidence": None, "box": box[3:7]}], media=(media, t))
    return ev


def goods_event(db: Session, org: m.Organization, at: datetime, text: str, qty: int, code: str, direction: str = "outgoing", employee: str | None = None) -> m.Event:
    cam = camera(db, org, "hovli")
    ev, _, _ = events.ingest(db, org, camera_ref=cam.code, text=text, occurred_at=at, key=f"demo:{uuid.uuid4()}", source="demo", category="goods_movement", direction=direction,
                             object_count=Decimal(qty), product_code=code, employee_code=employee, media=("hovli", GOODS_AT), detections=demo_media.boxes_at(cam, GOODS_AT))
    return ev


def simulate(db: Session, org: m.Organization, scenario: str) -> m.Event:
    only_demo(org)
    t = now()
    if scenario in SCENARIOS:
        return safety_event(db, org, scenario, t)
    if scenario == "after_hours":
        cam = camera(db, org, "koridor")
        night = datetime.combine(local(t).date(), time(23, 14, 9), tzinfo=TASHKENT)
        cue = next(c for c in demo_media.cues(cam) if c["type"] == "person")
        return cue_event(db, org, cam, cue, night if night <= t else night - timedelta(days=1), f"demo:{uuid.uuid4()}")[0]
    at = work_moment(t)
    if scenario == "no_document":
        return goods_event(db, org, at, "3 ta quti chiqish darvozasiga olib o‘tildi (demo skaner)", 3, "Q-77")
    wh = camera(db, org, "hovli").warehouse
    if scenario == "mismatch":   # hujjatda 8 ta, kuzatuvda 11 ta: farq uchun ehtimoliy xavf bahosi chiqadi
        add_doc(db, org, wh, "outgoing", str(600 + org.event_counter), at - timedelta(minutes=4), "Q-22", "Quti 60×40", 8)
        return goods_event(db, org, at, "11 ta quti olib chiqildi (demo skaner)", 11, "Q-22")
    add_doc(db, org, wh, "outgoing", str(600 + org.event_counter), at - timedelta(minutes=6), "Q-10", "Quti 40×30", 12)
    return goods_event(db, org, at, "12 ta quti yuklash zonasiga o‘tkazildi (demo skaner)", 12, "Q-10")


def work_moment(t: datetime) -> datetime:
    """Ish vaqti ichidagi eng yaqin o'tgan lahza (kechasi demo ko'rsatilganda ham ssenariy to'g'ri ishlasin)."""
    lt = local(t)
    while lt.isoweekday() == 7 or not time(8, 30) <= lt.time() <= time(18, 0):
        lt = datetime.combine(lt.date() if lt.time() > time(18, 0) and lt.isoweekday() != 7 else lt.date() - timedelta(days=1), time(14, 42, 19), tzinfo=TASHKENT)
    return lt


def add_doc(db: Session, org, wh, dtype: str, number: str, at: datetime, code: str, name: str, qty: int, emp=None, partner: str | None = None) -> m.InventoryDocument:
    d = m.InventoryDocument(org_id=org.id, warehouse_id=wh.id, employee_id=emp.id if emp else None, responsible_name=emp.full_name if emp else None, doc_type=dtype, number=number, counterparty=partner,
                            doc_date=at.replace(second=0, microsecond=0), status="posted", source="demo",
                            lines=[m.DocumentLine(org_id=org.id, line_no=1, product_code=code, product_name=name, quantity=Decimal(qty), unit="quti", unit_value=Decimal(VALUE[code]))])
    db.add(d)
    db.flush()
    return d


def wipe(db: Session, org: m.Organization) -> None:
    """Demo yozuvlarini o'chiradi. Foydalanuvchilar, a'zolik va audit jurnali qoladi."""
    only_demo(org)
    for t in (m.ReportDelivery, m.Report, m.ReportSchedule, m.FinanceLine, m.FinanceEntry, m.LossExposure, m.Alert, m.Notification, m.EventHistory, m.EventEvidence, m.Event, m.CameraZone, m.Camera, m.PayrollAdjustment, m.PayrollRecord, m.PayrollPeriod, m.FaceAttempt, m.FaceTemplate, m.FaceConsent,
              m.AttendanceCorrection, m.AttendanceRecord, m.EmployeeRate, m.DocumentLine, m.InventoryDocument, m.DocumentImport, m.Employee, m.FinanceUnit, m.Shift, m.Warehouse, m.TelegramRecipient, m.TelegramLinkCode, m.Integration):
        db.execute(delete(t).where(t.org_id == org.id))
    org.event_counter = org.finance_counter = org.report_counter = 0
    db.execute(update(m.Membership).where(m.Membership.org_id == org.id).values(report_units=[], report_access=None, report_kinds=None))
    db.flush()
    db.expire_all()


def reset(db: Session, org: m.Organization, user: m.User) -> None:
    wipe(db, org)
    seed(db, org, user)
    shutil.rmtree(storage.root() / str(org.id), ignore_errors=True)


def seed(db: Session, org: m.Organization, user: m.User) -> None:
    if not org.is_demo:
        raise RuntimeError("Demo ma'lumot faqat is_demo tashkilotga yoziladi")
    rnd = random.Random(7)
    db.info["quiet"] = True      # tarixiy yozuvlar kritik hisobot ochmaydi
    org.settings = OrgSettings().model_dump(mode="json")
    wd = [1, 2, 3, 4, 5, 6]
    whs = [m.Warehouse(org_id=org.id, code="A", name="Asosiy ombor", address="Toshkent sh., Sergeli (namuna)", work_start=time(8), work_end=time(19), work_days=wd),
           m.Warehouse(org_id=org.id, code="B", name="Yuklash terminali", address="Toshkent sh., Sergeli, 2-darvoza (namuna)", work_start=time(8), work_end=time(20), work_days=wd)]
    day_s = m.Shift(org_id=org.id, name="Kunduzgi smena", start_time=time(8), end_time=time(17), break_minutes=60, grace_minutes=10, work_days=wd)
    night_s = m.Shift(org_id=org.id, name="Tungi smena", start_time=time(20), end_time=time(6), break_minutes=60, grace_minutes=10, work_days=wd)
    shops = [m.FinanceUnit(org_id=org.id, kind="workshop", name=n) for n in WORKSHOPS]
    db.add_all([*whs, day_s, night_s, *shops])
    db.flush()
    for w in whs:
        finance.sync_unit(db, w)
    db.flush()
    units = {**{u.name: u.id for u in shops}, **{w.code: db.scalar(select(m.FinanceUnit.id).where(m.FinanceUnit.warehouse_id == w.id)) for w in whs}, None: None}
    cams = {}
    for code, name, zone, zt, media, w in CAMS:
        c = cams[media] = m.Camera(org_id=org.id, warehouse_id=whs[w].id, code=code, name=name, zone=zone, zone_type=zt, source="demo", demo_media=media)
        db.add(c)
        db.flush()
        for zn, poly, objs, sev in ZONES[media]:
            db.add(m.CameraZone(org_id=org.id, camera_id=c.id, name=zn, polygon=poly, objects=objs, severity=sev, cooldown_seconds=8))
        db.flush()
        db.refresh(c)
    first_month = (today().replace(day=1) - timedelta(days=1)).replace(day=1)
    older = finance.shift_months(first_month, -1)     # oylik hisobot oldingi oy bilan taqqoslansin
    emps = []
    for i, (code, name, pos, rate) in enumerate(STAFF):
        e = m.Employee(org_id=org.id, warehouse_id=whs[1 if i in (1, 6) else 0].id, shift_id=night_s.id if i == 7 else day_s.id, code=code, full_name=name, position=pos, department="Ombor", hired_on=older, finance_unit_id=units[UNIT_OF[i]])
        db.add(e)
        db.flush()
        db.add(m.EmployeeRate(org_id=org.id, employee_id=e.id, effective_from=older, **({"pay_mode": "monthly_by_days", "monthly_salary": Decimal(rate)} if rate >= 1_000_000 else {"daily_rate": Decimal(rate)})))
        emps.append(e)
    _attendance(db, org, emps, day_s, night_s, first_month, rnd)
    _attendance(db, org, emps, day_s, night_s, older, random.Random(11), first_month)
    _history(db, org, user, cams, older, random.Random(13))
    _events(db, org, user, cams, emps, whs, rnd)
    last = first_month.replace(day=28) + timedelta(days=4)
    cfg = org_settings(org)
    p = m.PayrollPeriod(org_id=org.id, name=f"{MONTHS[first_month.month - 1]} {first_month.year}", start_date=first_month, end_date=last - timedelta(days=last.day), overtime_multiplier=cfg.overtime_multiplier)
    db.add(p)
    db.flush()
    db.add_all([m.PayrollAdjustment(org_id=org.id, period_id=p.id, employee_id=emps[0].id, kind="bonus", amount=Decimal(350000), reason="Namuna: oylik KPI"),
                m.PayrollAdjustment(org_id=org.id, period_id=p.id, employee_id=emps[1].id, kind="deduction", amount=Decimal(120000), reason="Namuna: avans ushlanmasi")])
    db.flush()
    payroll.recalculate(db, p)
    alerts.push(db, org, "payroll", "info", f"Ish haqi davri tayyor: {p.name}", "Hisob-kitobni ko‘rib chiqib yakunlang", f"/ish-haqi/{p.id}", "payroll.view", f"payroll:{p.id}")
    _finance(db, org, user, units, first_month, rnd)
    _reports(db, org)
    db.info.pop("quiet", None)


def _attendance(db: Session, org, emps, day_s, night_s, first: date, rnd: random.Random, until: date | None = None) -> None:
    cfg, day = org_settings(org), first
    while day <= today() and (until is None or day < until):
        if day.isoweekday() != 7:
            for i, e in enumerate(emps):
                if day != today() and rnd.random() < 0.05:
                    continue
                night = i == 7
                base_in, base_out = (time(20), time(6)) if night else (time(8), time(17))
                t_in = datetime.combine(day, base_in, tzinfo=TASHKENT) + timedelta(minutes=rnd.choice([-6, -3, 0, 2, 4, 7, 18 if i == 2 else 5]))
                if day == today() and i == 5:
                    t_in = datetime.combine(day, time(8, 34), tzinfo=TASHKENT)   # bugungi kechikish: istisnolar bo'sh turmasin
                t_out = datetime.combine(day + timedelta(days=night), base_out, tzinfo=TASHKENT) + timedelta(minutes=rnd.choice([0, 3, 5, 8, 45, 90] if i != 4 else [2, 4]))
                if not night and day != today() and rnd.random() < 0.04:
                    t_out = datetime.combine(day, time(12, 10), tzinfo=TASHKENT)      # yarim kun ishlagan
                if t_in > now():
                    continue
                recent = (today() - day).days
                pending = recent in (1, 2) and i in (1, 4)     # menejer tasdig'ini kutayotganlar
                shift = night_s if night else day_s
                rec = m.AttendanceRecord(org_id=org.id, employee_id=e.id, warehouse_id=e.warehouse_id, shift_id=shift.id, work_date=day, check_in_at=t_in, check_out_at=t_out if t_out <= now() else None,
                                         check_in_method="demo", check_out_method="demo" if t_out <= now() else None, verification="pending" if pending else "verified", verified_at=None if pending else now())
                attendance.recompute(rec, shift, cfg)
                db.add(rec)
                if day == today() and rec.late_minutes:
                    alerts.push(db, org, "attendance", "warning", f"{e.full_name} kechikdi", f"{rec.late_minutes} daqiqa, {fmt(t_in, '%H:%M')} da keldi", "/davomat", "attendance.view", f"late:{e.id}:{day}")
        day += timedelta(days=1)
    db.flush()


def _backdate(db: Session, ev: m.Event, at: datetime) -> None:
    """Tarix va bildirishnoma vaqti hodisa vaqtiga mos bo'lsin (yozuvlar hozir yaratilgan)."""
    ev.received_at = at + timedelta(seconds=2)
    db.execute(update(m.EventHistory).where(m.EventHistory.event_id == ev.id).values(created_at=at + timedelta(seconds=2)))
    db.execute(update(m.Alert).where(m.Alert.event_id == ev.id).values(created_at=at + timedelta(seconds=2)))


def _decide(db: Session, ev: m.Event, user: m.User, to: str, at: datetime, note: str | None = None, kind: str | None = None) -> None:
    events.transition(db, ev, to, user_id=user.id, note=note, kind=kind, channel="web")
    db.flush()
    last = db.scalar(select(func.max(m.EventHistory.id)).where(m.EventHistory.event_id == ev.id))
    db.execute(update(m.EventHistory).where(m.EventHistory.id == last).values(created_at=at))


def _events(db: Session, org, user, cams: dict, emps, whs, rnd: random.Random) -> None:
    pool = {k: demo_media.cues(c) for k, c in cams.items()}
    pick = lambda media, typ: [c for c in pool[media] if c["type"] == typ]  # noqa: E731
    base = work_moment(now() - timedelta(days=1)).date()
    at = lambda h, mi, back=0: datetime.combine(base - timedelta(days=back), time(h, mi, rnd.randrange(5, 55)), tzinfo=TASHKENT)  # noqa: E731

    def cue(media: str, typ: str, when: datetime, n: int = 0) -> m.Event | None:
        xs = pick(media, typ)
        if not xs or when > now():
            return None
        ev, _ = cue_event(db, org, cams[media], xs[n % len(xs)], when, f"demo:{uuid.uuid4()}")
        _backdate(db, ev, when)
        return ev

    def goods(when: datetime, *a, **k) -> m.Event:
        ev = goods_event(db, org, when, *a, **k)
        _backdate(db, ev, when)
        return ev

    def safety(name: str, when: datetime) -> m.Event | None:
        if when > now():
            return None
        ev = safety_event(db, org, name, when)
        _backdate(db, ev, when)
        return ev

    wh = whs[1]
    # Hujjatlar: mos, miqdori farqli, kimdir mas'ul, harakati ko'rinmagan
    for num, back, h, mi, code, name, qty, e, typ, partner in (
            ("418", 0, 9, 10, "Q-10", "Quti 40×30", 12, 0, "outgoing", "“Samo Savdo” MChJ"), ("419", 0, 11, 35, "Q-22", "Quti 60×40", 8, 2, "outgoing", "“Orient Trade” MChJ"), ("204", 0, 12, 50, "Q-10", "Quti 40×30", 40, 3, "incoming", "“Karton Plast” MChJ"),
            ("415", 1, 10, 5, "Q-22", "Quti 60×40", 20, 0, "outgoing", "“Samo Savdo” MChJ"), ("416", 1, 15, 20, "Q-31", "Idishlar to‘plami", 6, 6, "outgoing", "“Zamin Market” MChJ"), ("203", 2, 9, 40, "Q-31", "Idishlar to‘plami", 60, 3, "incoming", "“Chinni” QK"),
            ("412", 3, 14, 0, "Q-10", "Quti 40×30", 15, 0, "outgoing", "“Orient Trade” MChJ"), ("202", 5, 11, 15, "Q-22", "Quti 60×40", 35, 3, "incoming", "“Karton Plast” MChJ"),
            ("409", 6, 15, 30, "Q-31", "Idishlar to‘plami", 10, 0, "outgoing", "“Zamin Market” MChJ"), ("407", 8, 10, 40, "Q-10", "Quti 40×30", 30, 6, "outgoing", "“Samo Savdo” MChJ"),
            ("188", 34, 10, 20, "Q-77", "Elektr choynak", 24, 3, "incoming", "“Artel Savdo” (namuna)")):
        add_doc(db, org, wh, typ, num, at(h, mi, back), code, name, qty, emps[e], partner)
    goods(at(9, 14), "12 ta quti yuklash zonasiga o‘tkazildi (demo skaner)", 12, "Q-10", employee="X-001")
    goods(at(11, 41), "10 ta quti olib chiqildi (demo skaner)", 10, "Q-22")                         # hujjatda 8 ta
    e_no = goods(at(14, 42), "3 ta quti chiqish darvozasiga olib o‘tildi (demo skaner)", 3, "Q-77")   # hujjat yo'q
    goods(at(10, 9, 1), "20 ta quti yuklandi (demo skaner)", 20, "Q-22", employee="X-001")
    goods(at(15, 26, 1), "6 ta to‘plam yuklandi (demo skaner)", 6, "Q-31", employee="X-002")           # hujjatdagi mas'ul boshqa
    e_old = goods(at(16, 40, 3), "10 ta quti olib chiqildi (demo skaner)", 10, "Q-22")
    _decide(db, e_old, user, "under_review", at(16, 52, 3))
    _decide(db, e_old, user, "confirmed", at(17, 30, 3), "Namuna: hujjatsiz chiqim, inventarizatsiyada 10 quti kam chiqdi", "inventory_discrepancy")
    _decide(db, e_no, user, "under_review", at(14, 58))
    # Moliyaviy taklifga asos bo'ladigan tasdiqlangan hodisalar: biri kutmoqda, biri rad etiladi
    e_wait = goods(at(15, 37, 6), "14 ta to‘plam yuklandi (demo skaner)", 14, "Q-31")
    _decide(db, e_wait, user, "confirmed", at(17, 5, 6), "Namuna: 4 ta to‘plam hujjatga kiritilmagan", "inventory_discrepancy")
    e_rej = goods(at(10, 46, 8), "33 ta quti yuklandi (demo skaner)", 33, "Q-10")
    _decide(db, e_rej, user, "confirmed", at(11, 30, 8), "Namuna: hujjatdan 3 ta ortiq quti yuklangan", "inventory_discrepancy")

    # Oxirgi ikki hafta: haqiqiy aniqlashlar turli vaqtlarga joylashtirilgan
    for back in range(12, 0, -1):
        for n, (media, typ, h) in enumerate((("koridor", "person", 8), ("yolak", "person", 10), ("hovli", "vehicle", 11), ("zal", "person", 13), ("hovli", "vehicle", 15), ("yolak", "zone", 16))):
            if rnd.random() < 0.72:
                ev = cue(media, typ, at(h, rnd.randrange(3, 55), back), back + n)
                if ev and ev.is_incident and back > 1:
                    _decide(db, ev, user, "resolved" if rnd.random() < 0.6 else "false_positive", ev.occurred_at + timedelta(minutes=rnd.randrange(6, 50)), "Namuna: rejadagi ish, xavf yo‘q")
    ev = cue("zal", "zone", at(15, 6, 4), 1)
    if ev:
        _decide(db, ev, user, "confirmed", ev.occurred_at + timedelta(minutes=22), "Namuna: xodim ogohlantirildi, hudud qayta belgilandi", "security_breach")
    cue("koridor", "person", at(22, 18))
    ev = cue("zal", "person", at(21, 5, 5))
    if ev:
        _decide(db, ev, user, "false_positive", ev.occurred_at + timedelta(minutes=14), "Namuna: rejalashtirilgan inventarizatsiya")
    ev = safety("ppe_vest", at(10, 25, 2))
    _decide(db, ev, user, "resolved", ev.occurred_at + timedelta(minutes=9), "Namuna: jilet berildi")
    safety("posture", at(13, 12, 1))

    # Bugungi kun: tasma va signal oqimi bo'sh turmasin
    t0 = lambda h, mi: datetime.combine(today(), time(h, mi, rnd.randrange(5, 55)), tzinfo=TASHKENT)  # noqa: E731
    if today().isoweekday() != 7:
        for n, (h, mi, media, typ) in enumerate(((3, 12, "koridor", "person"), (7, 54, "koridor", "person"), (8, 31, "koridor", "person"), (8, 47, "hovli", "vehicle"), (9, 20, "yolak", "person"), (9, 52, "zal", "person"),
                                                 (10, 12, "hovli", "vehicle"), (10, 38, "zal", "zone"), (11, 5, "yolak", "person"), (11, 44, "hovli", "zone"), (12, 26, "yolak", "zone"), (13, 20, "zal", "person"),
                                                 (14, 3, "hovli", "vehicle"), (14, 41, "yolak", "person"), (15, 47, "zal", "zone"), (16, 22, "hovli", "vehicle"), (17, 35, "koridor", "person"))):
            cue(media, typ, t0(h, mi), n)
        safety("ppe_helmet", t0(9, 33))
        safety("fall", t0(12, 48))
    # Bir kundan eski bildirishnomalar o'qilgan
    old = list(db.scalars(select(m.Alert.id).where(m.Alert.org_id == org.id, m.Alert.created_at < now() - timedelta(hours=30))))
    db.add_all([m.AlertRead(alert_id=i, user_id=user.id) for i in old])
    db.flush()


def _history(db: Session, org, user, cams: dict, first: date, rnd: random.Random) -> None:
    """Eski davr (13 kundan oldin): haqiqiy aniqlashlarning nusxalari boshqa kunlarga joylashtiriladi. Haftalik va oylik taqqoslash uchun."""
    end = work_moment(now() - timedelta(days=1)).date() - timedelta(days=13)
    plan = [("koridor", "person", 8), ("yolak", "person", 10), ("hovli", "vehicle", 11), ("zal", "person", 13), ("hovli", "vehicle", 15), ("yolak", "zone", 16), ("zal", "zone", 14)]
    proto, E, H = [], m.Event, m.EventHistory
    d0 = first
    while d0.isoweekday() == 7:
        d0 += timedelta(days=1)
    for media, typ, h in plan:
        for c in [c for c in demo_media.cues(cams[media]) if c["type"] == typ][:2]:
            when = datetime.combine(d0, time(h, rnd.randrange(3, 55), rnd.randrange(5, 55)), tzinfo=TASHKENT)
            ev, _ = cue_event(db, org, cams[media], c, when, f"demo:{uuid.uuid4()}")
            _backdate(db, ev, when)
            if ev.is_incident:
                _decide(db, ev, user, "resolved", when + timedelta(minutes=17), "Namuna: rejadagi ish, xavf yo‘q")
            proto.append((typ, h, ev))
            break
    db.flush()
    db.execute(delete(m.Alert).where(m.Alert.org_id == org.id, m.Alert.event_id.in_([e.id for _, _, e in proto])))
    skip = {"id", "number", "occurred_at", "received_at", "idempotency_key"}
    cols = [c.key for c in m.Event.__table__.columns if c.key not in skip]
    rows, hist, day, num = [], [], d0 + timedelta(days=1), db.scalar(select(m.Organization.event_counter).where(m.Organization.id == org.id))
    while day <= end:
        if day.isoweekday() != 7:
            for typ, h, p in sorted(proto, key=lambda x: x[1]):
                if rnd.random() > (0.35 if typ == "zone" else 0.7):
                    continue
                t = datetime.combine(day, time(h, rnd.randrange(3, 55), rnd.randrange(5, 55)), tzinfo=TASHKENT)
                num += 1
                i = uuid.uuid4()
                st = "false_positive" if p.is_incident and rnd.random() < 0.35 else p.status
                rows.append({**{c: getattr(p, c) for c in cols}, "id": i, "number": num, "occurred_at": t, "received_at": t + timedelta(seconds=2), "idempotency_key": f"demo:{uuid.uuid4()}", "status": st})
                hist.append({"org_id": org.id, "event_id": i, "action": "received", "from_status": None, "to_status": "new", "note": None, "user_id": None, "channel": "system", "created_at": t + timedelta(seconds=2)})
                if p.is_incident:
                    hist.append({"org_id": org.id, "event_id": i, "action": "status", "from_status": "new", "to_status": st, "note": "Namuna: rejadagi ish, xavf yo‘q", "user_id": user.id, "channel": "web", "created_at": t + timedelta(minutes=rnd.randrange(6, 50))})
        day += timedelta(days=1)
    if rows:
        db.execute(insert(E), rows)
        db.execute(insert(H), hist)
        db.execute(update(m.Organization).where(m.Organization.id == org.id).values(event_counter=num))
        db.refresh(org, ["event_counter"])


def _reports(db: Session, org: m.Organization) -> None:
    """Hisobotlar tarixi: agentning o'zi ishlatadigan yo'l bilan tuziladi, faqat vaqti o'tgan jadval vaqtlariga qo'yilgan."""
    t = now()
    jobs.ensure_schedules(db, org.id, t)
    db.flush()
    slots: list[tuple[datetime, str]] = []
    for s in db.scalars(select(m.ReportSchedule).where(m.ReportSchedule.org_id == org.id)):
        d, n = local(t).date(), {"daily": 4, "weekly": 2, "monthly": 1}[s.kind]
        while n:
            at = datetime.combine(d, time(s.hour, s.minute), tzinfo=TASHKENT)
            if at < t and (s.kind == "daily" or s.kind == "weekly" and d.isoweekday() == s.weekday or s.kind == "monthly" and d.day == s.month_day):
                slots.append((at, s.kind))
                n -= 1
            d -= timedelta(days=1)
    for at, kind in sorted(slots):
        a, b = jobs.slot_period(kind, at)
        r = jobs.enqueue(db, org.id, kind, a, b, trigger="schedule", key=f"{kind}:{local(a):%Y-%m-%d}")
        data, _ = jobs.compute(db, r)
        data["source"]["collected_at"] = at.isoformat()
        story = narrate.build(kind, data, set(), False)
        jobs.check_numbers(data, story)
        r.created_at = at
        jobs.store(db, r, data, story, at + timedelta(seconds=3))
        db.execute(update(m.ReportDelivery).where(m.ReportDelivery.report_id == r.id).values(created_at=at + timedelta(seconds=3), updated_at=at + timedelta(seconds=3)))
        db.execute(update(m.Alert).where(m.Alert.org_id == org.id, m.Alert.dedupe_key == f"report:{r.id}").values(created_at=at + timedelta(seconds=3)))
    db.flush()


def critical(db: Session, org: m.Organization, scenario: str) -> m.Event:
    """Kritik signal simulyatsiyasi. Hodisa DEMO deb belgilanadi, hisobot va takror oralig'i esa haqiqiy yo'ldan o'tadi."""
    only_demo(org)
    t = now()
    if scenario == "fall":
        return safety_event(db, org, "fall", t)
    if scenario == "mismatch":
        add_doc(db, org, camera(db, org, "hovli").warehouse, "outgoing", str(600 + org.event_counter), t - timedelta(minutes=4), "Q-22", "Quti 60×40", 8)
        return goods_event(db, org, t, "13 ta quti olib chiqildi (demo skaner)", 13, "Q-22")
    ev, _, _ = events.ingest(db, org, camera_ref=camera(db, org, "koridor").code, text="DEMO — simulyatsiya. Kamera bilan aloqa uzildi, video kelmayapti.", occurred_at=t, key=f"demo:{uuid.uuid4()}", source="demo", category="camera_error", title="Kamera uzildi (demo)")
    ev.is_simulated = True
    db.flush()
    return ev


def _finance(db: Session, org, user, units: dict, last_month: date, rnd: random.Random) -> None:
    """Ikki yillik izchil namuna. O'tgan oyning ish haqi atayin yo'q: u davr yakunlanganda bog'langan yozuv bo'lib tushadi (ssenariy F)."""
    pack, box, a, b = units[WORKSHOPS[0]], units[WORKSHOPS[1]], units["A"], units["B"]
    mln = lambda lo, hi: Decimal(rnd.randrange(int(lo * 100), int(hi * 100))) * 10_000  # noqa: E731
    plan = [  # tur, turkum, bo'linma, kun, oraliq (mln so'm), izoh
        ("income", "production", box, 12, (96, 122), "Karton quti partiyasi"), ("income", "product_sales", box, 24, (34, 46), "Quti chakana savdosi"), ("income", "service", pack, 18, (41, 55), "Qadoqlash xizmati"),
        ("income", "service", a, 10, (29, 37), "Saqlash xizmati"), ("income", "service", b, 21, (17, 24), "Yuklash-tushirish xizmati"),
        ("expense", "raw_materials", box, 5, (62, 78), "Karton va yelim"), ("expense", "utilities", box, 20, (6, 9), "Elektr energiyasi"), ("expense", "maintenance", box, 15, (2, 5), "Uskunaga xizmat ko‘rsatish"),
        ("expense", "raw_materials", pack, 6, (17, 23), "Qadoqlash plyonkasi"), ("expense", "utilities", pack, 20, (2, 4), "Elektr energiyasi"), ("expense", "warehouse_ops", a, 9, (6, 10), "Tokcha, yorliq va tozalash"),
        ("expense", "utilities", a, 20, (4, 6), "Isitish va yoritish"), ("expense", "logistics", b, 16, (13, 19), "Yoqilg‘i va ijara transporti"), ("expense", "maintenance", b, 22, (1, 3), "Yuk ko‘targich ta’miri"),
        ("expense", "other_expense", None, 8, (9, 13), "Ofis ijarasi, aloqa va xizmatlar"),
    ]
    extra = {3: ("income", "other_income", None, 14, (4, 7), "Eski palletlar sotuvi"), 5: ("expense", "equipment", box, 11, (28, 34), "Kesish dastgohi pichoqlari"), 8: ("expense", "equipment", b, 13, (16, 21), "Qo‘l telejkalari"), 10: ("income", "other_income", None, 26, (3, 6), "Makulatura topshirildi")}
    cur, rows = today().replace(day=1), []
    for back in range(24, -1, -1):
        mon = finance.shift_months(cur, -back)
        g = Decimal(1000 - 7 * back) / 1000   # ikki yil davomida sekin o'sish
        for kind, cat, unit, dd, (lo, hi), text in plan + ([extra[back % 12]] if back % 12 in extra else []):
            rows.append((mon.replace(day=dd), kind, cat, [(unit, (mln(lo, hi) * g / 10_000).quantize(Decimal(1)) * 10_000)], f"{text}, {MONTHS[mon.month - 1].lower()}"))
        if back > 1:
            pay = [(a, mln(15, 17)), (b, mln(8.4, 9.6)), (box, mln(4.2, 4.8)), (pack, mln(3.6, 4.1)), (None, mln(4.4, 5))]
            rows.append((finance.shift_months(mon, 1) - timedelta(days=1), "expense", "payroll", pay, f"Ish haqi: {MONTHS[mon.month - 1]} {mon.year} (tarixiy namuna)"))
    rows = sorted((r for r in rows if r[0] <= today()), key=lambda x: x[0])
    first = finance.next_number(db, org.id, len(rows)) - len(rows) + 1
    with db.no_autoflush:
        for n, (d, kind, cat, parts, text) in enumerate(rows, first):
            finance.create(db, org, number=n, kind=kind, category=cat, amount=sum((x for _, x in parts), Decimal(0)), entry_date=d, description=text, parts=parts, user_id=user.id, status="approved", origin="seed", decided_at=datetime.combine(d, time(17, 30), tzinfo=TASHKENT))
    one = lambda kind, cat, unit, amount, back, text, status="draft", **k: finance.create(db, org, kind=kind, category=cat, amount=Decimal(amount), entry_date=today() - timedelta(days=back), description=text, parts=[(unit, Decimal(amount))], user_id=user.id, status=status, **k)  # noqa: E731
    one("expense", "maintenance", a, 4_800_000, 2, "Namuna: tokcha mahkamlagichlari", "pending")
    one("income", "service", pack, 7_350_000, 1, "Namuna: shoshilinch qadoqlash buyurtmasi", "pending")
    one("expense", "logistics", b, 2_150_000, 0, "Namuna: qo‘shimcha reys, hujjati kutilmoqda")
    one("expense", "equipment", a, 9_600_000, 9, "Namuna: ikkinchi shtrix-kod skaneri", "rejected", decision_note="Namuna: bu chorakda rejalashtirilmagan")
    one("expense", "utilities", pack, 3_100_000, 12, "Namuna: elektr uchun ikki marta kiritilgan hisob", "reversed", decided_by=user.id, decided_at=now() - timedelta(days=11), decision_note="Namuna: takroriy yozuv")
    # Hodisa → xavf → taklif: tasdiqlangan, rad etilgan, kutayotgan va hali faqat baholangan
    E = m.Event
    seen = list(db.scalars(select(E).where(E.org_id == org.id, E.category == "goods_movement")))
    pick = lambda part: next(e for e in seen if e.description.startswith(part) and (e.confirmed_kind or e.status == "under_review"))  # noqa: E731
    for part, status, note, answer in (("33 ta quti", "rejected", "3 ta ortiq quti uchun zarar taklifi", "Namuna: qutilar ertasi kuni qaytarilgan, zarar yo‘q"), ("10 ta quti olib", "approved", "10 ta quti bo‘yicha inventarizatsiya kamomadi", "Namuna: inventarizatsiya dalolatnomasi asosida"),
                                       ("14 ta to‘plam", "pending", "Hujjatsiz chiqqan 4 ta to‘plam qiymati", None), ("3 ta quti chiqish", None, None, None)):
        ev = pick(part)
        s = finance.suggest(db, ev)
        finance.set_exposure(db, org, ev, quantity=s["quantity"], unit_value=s["unit_value"], line_id=s["line_id"], note="Namuna: " + s["text"], user_id=user.id)
        if status:
            e = finance.propose(db, org, ev, note="Namuna: " + note, user=user, status=status)
            e.decision_note = answer
    db.flush()


def finance_event(db: Session, org: m.Organization, kind: str, user: m.User) -> m.FinanceEntry:
    """Ssenariy A va B: bitta simulyatsiya qilingan daromad yoki xarajat, darhol tasdiqlangan."""
    only_demo(org)
    U = m.FinanceUnit
    xs = list(db.scalars(select(U).where(U.org_id == org.id, U.is_active).order_by(U.name)))
    if not xs:
        raise AppError(409, "demo_outdated", "Demo ma’lumotlari eski. “Demoni tiklash” tugmasini bosing.")
    shop = [u for u in xs if u.kind == "workshop"] or xs
    unit, cat, text, lo, hi = random.choice([(random.choice(shop), "production", "Simulyatsiya: yangi buyurtma", 12, 38), (random.choice(xs), "service", "Simulyatsiya: xizmat ko‘rsatildi", 5, 16)] if kind == "income" else
                                            [(random.choice(shop), "raw_materials", "Simulyatsiya: xomashyo xaridi", 6, 21), (random.choice(xs), "maintenance", "Simulyatsiya: kutilmagan ta’mirlash", 2, 9), (random.choice(xs), "utilities", "Simulyatsiya: kommunal hisob", 1, 5)])
    amount = Decimal(random.randrange(lo * 10, hi * 10)) * 100_000
    return finance.create(db, org, kind=kind, category=cat, amount=amount, entry_date=today(), description=text, parts=[(unit.id, amount)], user_id=user.id, status="approved")

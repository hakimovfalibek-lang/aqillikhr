"""Jonli monitoring sahifasi: ko'rsatkichlar, signal oqimi va AI holati. Hammasi shu tashkilot yozuvlaridan."""
from datetime import timedelta

from sqlalchemy import func, select

from .. import models as m
from ..deps import Ctx
from ..timeutil import day_bounds, local, now, today
from . import demo_media, events

SAFETY = ("ppe_violation", "fall_detected")
GROUPS = {"people": ("person_appeared",), "safety": SAFETY, "zone": ("zone_breach",), "vehicles": ("vehicle_detected",)}


def event_card(e: m.Event) -> dict:
    """Signal va uning dalili bitta yozuvdan olinadi: boshqa hodisaning rasmi tushib qolishi mumkin emas."""
    img = next((x for x in e.evidence if x.kind == "image" and not x.purged_at), None)
    return {"id": e.id, "number": e.number, "category": e.category, "title": e.title, "description": e.description, "severity": e.severity, "status": e.status, "is_incident": e.is_incident,
            "camera_id": e.camera_id, "camera": e.camera_label, "zone": e.zone, "occurred_at": e.occurred_at, "source": e.source, "is_simulated": e.is_simulated, "object_type": e.object_type,
            "track_id": e.track_id, "zone_id": e.zone_id, "confidence": float(e.ai_confidence) if e.ai_confidence is not None else None, "detections": e.detections,
            "media": demo_media.still(e.media_key, float(e.media_at), e.track_id) if e.media_key else None, "image_id": img.id if img else None}


def counts(ctx: Ctx, d0, d1) -> dict:
    """Bir kunlik ko'rsatkichlar va soatlik qatorlar. "People" — hodisalarda ko'ringan odamlar yig'indisi, noyob shaxslar soni emas."""
    db, E = ctx.db, m.Event
    base = (E.org_id == ctx.org.id, E.occurred_at >= d0, E.occurred_at < d1)
    out = {k: {"value": 0, "hours": [0] * 24} for k in GROUPS}
    for cat, at, people in db.execute(select(E.category, E.occurred_at, E.person_count).where(*base, E.category.in_([c for g in GROUPS.values() for c in g]))):
        k = next(k for k, g in GROUPS.items() if cat in g)
        n = (people or 1) if k == "people" else 1
        out[k]["value"] += n
        out[k]["hours"][local(at).hour] += n
    inc = (E.org_id == ctx.org.id, E.is_incident, E.status.in_(events.OPEN_STATUSES))
    out["open_incidents"] = {"value": ctx.db.scalar(select(func.count()).select_from(E).where(*inc))}
    return out


def ai_status(ctx: Ctx, cams: list[m.Camera]) -> list[dict]:
    """Aniqlik foizi yo'q: u hech qayerda o'lchanmagan. Faqat model tayyorligi va oxirgi tahlil."""
    real = [c for c in cams if c.source == "real" and c.is_active]
    fresh = [c for c in real if c.last_inference_at and now() - c.last_inference_at < timedelta(seconds=15)]
    last = max((c.last_inference_at for c in real if c.last_inference_at), default=None)
    demo = [c for c in cams if c.source == "demo"]
    v = fresh[0].vision if fresh else {}
    model = v.get("model") or (demo_media.tracks(demo[0].demo_media)["model"] if demo else None)
    known = set(v.get("classes") or [])

    def one(key: str, title: str, on: bool, classes: set[str]) -> dict:
        if demo:
            state, text = "demo_footage", f"{model} natijasi, demo video ustida oldindan hisoblangan"
        elif not real:
            state, text = "idle", "Kamera qo‘shilmagan"
        elif not fresh:
            state, text = "idle", "Kamera dasturi hozir tahlil yubormayapti"
        elif not on:
            state, text = "off", "Kamera sozlamasida o‘chirilgan"
        elif classes and known and not classes & known:
            state, text = "unsupported", "Yuklangan model bu sinfni bilmaydi"
        else:
            state, text = "running", f"{len(fresh)} ta kamerada ishlayapti"
        return {"key": key, "title": title, "kind": "real", "state": state, "text": text, "model": model}
    zones = sum(1 for c in cams for z in c.zones if z.is_active)
    zone = one("zone", "Zona nazorati", True, set())
    zone["text"] = f"{zones} ta faol zona. {zone['text']}" if zones else "Zona chizilmagan"
    if not zones:
        zone["state"] = "idle"
    zone["model"] = "Ko‘pburchak va kuzatuv qoidasi"
    sim = {"kind": "demo", "state": "simulated" if demo else "not_available", "model": None,
           "text": "Simulyatsiya: model yo‘q, hodisani faqat demo tugma yaratadi" if demo else "Haqiqiy model hali yo‘q"}
    return [one("person", "Odam aniqlash", any(c.detect_person for c in cams), {"person"}),
            one("vehicle", "Transport aniqlash", any(c.detect_vehicle for c in cams), {"car", "truck", "bus", "motorcycle", "bicycle"}), zone,
            {"key": "ppe", "title": "Himoya vositasi (PPE)", **sim}, {"key": "fall", "title": "Yiqilishni aniqlash", **sim},
            {"key": "processing", "title": "Kamera tahlili", "kind": "info", "state": "running" if fresh else "demo_footage" if demo else "idle", "model": None, "last_inference_at": last,
             "fps": float(fresh[0].reported_fps) if fresh and fresh[0].reported_fps is not None else None, "inference_ms": v.get("inference_ms"),
             "text": f"Oxirgi kadr tahlili {v['inference_ms']:.0f} ms" if v.get("inference_ms") else "Demo video, jonli tahlil yo‘q" if demo else "O‘lchov yo‘q"}]


def build(ctx: Ctx) -> dict:
    db, E = ctx.db, m.Event
    cams = list(db.scalars(select(m.Camera).where(m.Camera.org_id == ctx.org.id).order_by(m.Camera.is_active.desc(), m.Camera.code)))
    d0, d1 = day_bounds(today())
    stream = db.scalars(select(E).where(E.org_id == ctx.org.id, E.category != "person_left").order_by(E.occurred_at.desc(), E.number.desc()).limit(40))
    return {"server_time": now(), "insights": counts(ctx, d0, d1), "alerts": [event_card(e) for e in stream], "ai": ai_status(ctx, cams)}

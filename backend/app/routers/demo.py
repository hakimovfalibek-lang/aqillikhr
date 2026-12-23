"""Demo tashkilot: video, ssenariylar va tiklash. Boshqa tashkilotda 403."""
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter
from fastapi.responses import FileResponse
from pydantic import BaseModel, StringConstraints

from .. import audit, models as m
from ..audit import plain
from ..deps import Ctx, get_owned, require
from ..errors import not_found
from ..orgsettings import org_settings
from ..security import limiter
from ..services import attendance, demo, demo_media, finance, monitoring
from ..timeutil import now

router = APIRouter(prefix="/demo", tags=["Demo"])


class EventIn(BaseModel):
    scenario: Literal["no_document", "mismatch", "after_hours", "normal", "ppe_helmet", "ppe_vest", "ppe_gear", "fall", "posture"]


class CueIn(BaseModel):
    camera_id: uuid.UUID
    cue_id: Annotated[str, StringConstraints(pattern=r"^[a-z]+-[0-9a-f-]{1,60}$", max_length=70)]
    session: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9]{8,32}$")]   # bitta ijro: video aylanganda hodisa takrorlanmaydi


class FinanceIn(BaseModel):
    kind: Literal["income", "expense"]


class FaceIn(BaseModel):
    employee_id: uuid.UUID
    scenario: Literal["success", "spoof"]


@router.post("/event", status_code=201)
def simulate_event(data: EventIn, ctx: Ctx = require("events.review")) -> dict:
    ev = demo.simulate(ctx.db, ctx.org, data.scenario)
    audit.log(ctx, "demo.event", "event", ev.id, f"Demo ssenariy: #{ev.number} {ev.title}")
    ctx.db.commit()
    ctx.db.refresh(ev)
    return plain(monitoring.event_card(ev))


@router.get("/cameras/{cid}/cues", summary="Demo videodagi haqiqiy aniqlashlar (joriy zonalar bo‘yicha)")
def camera_cues(cid: uuid.UUID, ctx: Ctx = require("evidence.view")) -> dict:
    demo.only_demo(ctx.org)
    c = get_owned(ctx, m.Camera, cid, "Kamera")
    if not c.demo_media:
        raise not_found("Demo video")
    d = demo_media.tracks(c.demo_media)
    return {"key": c.demo_media, "duration": d["duration"], "cues": demo_media.cues(c), "tracks": sorted(demo_media.allowed(c, d))}


@router.post("/cue", status_code=201, summary="Video aniqlash lahzasiga yetdi: hodisa yoziladi")
def cue(data: CueIn, ctx: Ctx = require("evidence.view", "events.view")) -> dict:
    limiter.check(f"cue:{ctx.user.id}", 240)
    c = get_owned(ctx, m.Camera, data.camera_id, "Kamera")
    ev, dup = demo.play_cue(ctx.db, ctx.org, c, data.cue_id, data.session)
    ctx.db.commit()
    ctx.db.refresh(ev)
    return plain({**monitoring.event_card(ev), "duplicate": dup})


@router.get("/media/{key}/{name}", summary="Demo video, uning qutilari va kadrlari")
def media(key: str, name: str, ctx: Ctx = require("evidence.view")) -> FileResponse:
    demo.only_demo(ctx.org)
    kinds = {"video.webm": "video/webm", "tracks.json": "application/json"}
    mime = kinds.get(name) or ("image/jpeg" if name.removesuffix(".jpg").isdigit() and name.endswith(".jpg") else None)
    path = demo_media.file(key, name if name in kinds else f"frames/{name}")
    if mime is None or not path.is_file():
        raise not_found("Demo fayl")
    return FileResponse(path, media_type=mime, headers={"Cache-Control": "private, max-age=86400"})


@router.post("/finance", status_code=201, summary="Simulyatsiya: tasdiqlangan daromad yoki xarajat")
def simulate_finance(data: FinanceIn, ctx: Ctx = require("finance.manage")) -> dict:
    limiter.check(f"demofin:{ctx.user.id}", 60)
    e = demo.finance_event(ctx.db, ctx.org, data.kind, ctx.user)
    what = f"F-{e.number} {'daromad' if data.kind == 'income' else 'xarajat'}: {finance.som(e.amount)} so‘m"
    audit.log(ctx, "finance.create", "finance_entry", e.id, f"Demo ssenariy: {what}")
    audit.log(ctx, "finance.approve", "finance_entry", e.id, f"Demo ssenariy tasdiqlandi: {what}", {"holat": "approved"})
    ctx.db.commit()
    return plain({"id": e.id, "number": e.number, "kind": e.kind, "amount": e.amount, "unit": e.lines[0].unit.name, "description": e.description})


@router.post("/reset", summary="Demo ma’lumotlarni boshlang‘ich holatga qaytarish")
def reset(ctx: Ctx = require("org.manage")) -> dict:
    demo.only_demo(ctx.org)
    limiter.check(f"demoreset:{ctx.org.id}", 6)
    demo.reset(ctx.db, ctx.org, ctx.user)
    audit.log(ctx, "demo.reset", "organization", ctx.org.id, "Demo ma’lumotlar tiklandi")
    ctx.db.commit()
    return {"ok": True}


@router.post("/face", status_code=201)
def simulate_face(data: FaceIn, ctx: Ctx = require("faceid.operate")) -> dict:
    demo.only_demo(ctx.org)
    e = get_owned(ctx, m.Employee, data.employee_id, "Xodim")
    att = m.FaceAttempt(org_id=ctx.org.id, employee_id=e.id, provider="demo", is_demo=True, outcome="spoof_suspected", created_by=ctx.user.id)
    res = {"outcome": "spoof_suspected", "message": "Demo: soxta urinish ssenariysi. Davomat qayd etilmadi.", "liveness": None, "demo": True}
    if data.scenario == "success":
        rec, act = attendance.clock(ctx.db, ctx.org, org_settings(ctx.org), e.id, at=now(), method="demo", verified=False)
        att.outcome, att.attendance_id = "accepted", rec.id
        res = {"outcome": "accepted_pending", "message": "Demo: davomat simulyatsiya qilindi, menejer tasdig‘i kutilmoqda.", "liveness": None, "demo": True, "action": act, "employee": e.full_name, "at": now()}
    ctx.db.add(att)
    audit.log(ctx, "demo.face", "employee", e.id, f"Demo Face ID: {e.full_name} ({data.scenario})")
    ctx.db.commit()
    return res

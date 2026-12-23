import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, File, UploadFile
from pydantic import BaseModel, StringConstraints
from sqlalchemy import select

from .. import audit, models as m
from ..audit import plain
from ..config import get_settings
from ..deps import Ctx, get_owned, require
from ..errors import AppError, conflict
from ..orgsettings import org_settings
from ..security import biometric_cipher, decrypt_template, limiter
from ..services import attendance, faceid, payroll, storage
from ..timeutil import now, today

router = APIRouter(prefix="/face", tags=["Face ID"])
MAX_FRAMES = 3
MESSAGES = {
    "accepted_pending": "Yuz tanildi, vaqt yozildi. Ish haqiga menejer tasdig‘idan keyin kiradi.",
    "no_face": "Kadrda yuz topilmadi. Kameraga to‘g‘ri qarang.", "multiple_faces": "Kadrda bir nechta yuz bor. Terminal oldida bitta kishi tursin.",
    "too_small": "Yuz juda uzoqda. Kameraga yaqinroq keling.", "spoof_suspected": "Tiriklik tekshiruvidan o‘tmadi, davomat yozilmadi. Yuzingiz oval ichiga sig‘adigan masofada turib, qayta urining.",
    "no_match": "Yuz ro‘yxatdagi xodimlarga mos kelmadi.",
}


class ConsentIn(BaseModel):
    document_ref: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]


def ready_provider(ctx: Ctx) -> faceid.FaceProvider:
    if ctx.org.is_demo:
        raise conflict("Demo tashkilotda haqiqiy biometrik ma’lumot yig‘ilmaydi. Demo ssenariydan foydalaning.", "demo_org")
    st = faceid.provider_status()
    if not st["ready"]:
        raise AppError(503, "faceid_unavailable", st["message"])
    return faceid.get_provider()


def read_frames(frames: list[UploadFile]) -> list[bytes]:
    if not 1 <= len(frames) <= MAX_FRAMES:
        raise AppError(422, "bad_frames", f"1 dan {MAX_FRAMES} gacha kadr yuboring.")
    out = []
    for f in frames:
        data = storage.read_limited(f.file, 3, "frames")
        storage.sniff_image(data)
        out.append(data)
    return out


@router.get("/status")
def status(ctx: Ctx = require()) -> dict:
    if ctx.org.is_demo:
        return {"ready": False, "demo": True, "provider": None, "recognition": False, "liveness": False,
                "message": "Demo tashkilot: natijalar simulyatsiya qilinadi, kamera kadri tahlil qilinmaydi."}
    return {**faceid.provider_status(), "demo": False}


@router.post("/consent/{eid}", status_code=201)
def grant(eid: uuid.UUID, data: ConsentIn, ctx: Ctx = require("biometrics.manage")) -> dict:
    e = get_owned(ctx, m.Employee, eid, "Xodim")
    C = m.FaceConsent
    if ctx.db.scalar(select(C.id).where(C.employee_id == e.id, C.revoked_at.is_(None))):
        raise conflict("Rozilik allaqachon qayd etilgan.")
    ctx.db.add(C(org_id=ctx.org.id, employee_id=e.id, document_ref=data.document_ref, recorded_by=ctx.user.id))
    audit.log(ctx, "biometrics.consent", "employee", e.id, f"{e.full_name}: biometrik rozilik qayd etildi", {"hujjat": data.document_ref})
    ctx.db.commit()
    return {"ok": True}


@router.delete("/consent/{eid}", status_code=204)
def revoke(eid: uuid.UUID, ctx: Ctx = require("biometrics.manage")) -> None:
    """Rozilik qaytarib olinsa shablon ham shu zahoti o'chadi."""
    e = get_owned(ctx, m.Employee, eid, "Xodim")
    for c in ctx.db.scalars(select(m.FaceConsent).where(m.FaceConsent.employee_id == e.id, m.FaceConsent.revoked_at.is_(None))):
        c.revoked_at = now()
    for t in ctx.db.scalars(select(m.FaceTemplate).where(m.FaceTemplate.employee_id == e.id)):
        ctx.db.delete(t)
    audit.log(ctx, "biometrics.revoke", "employee", e.id, f"{e.full_name}: rozilik bekor qilindi, shablon o‘chirildi")
    ctx.db.commit()


@router.post("/enroll/{eid}", status_code=201)
def enroll(eid: uuid.UUID, frames: Annotated[list[UploadFile], File()], ctx: Ctx = require("biometrics.manage")) -> dict:
    limiter.check(f"face:{ctx.user.id}", get_settings().face_rate_per_minute)
    e = get_owned(ctx, m.Employee, eid, "Xodim")
    if e.status != "active":
        raise conflict("Faqat faol xodimni ro‘yxatga olish mumkin.")
    if not ctx.db.scalar(select(m.FaceConsent.id).where(m.FaceConsent.employee_id == e.id, m.FaceConsent.revoked_at.is_(None))):
        raise conflict("Avval xodimning yozma roziligini qayd eting.", "consent_required")
    p = ready_provider(ctx)
    cfg = get_settings()
    results = [p.analyze(f) for f in read_frames(frames)]
    check_faces(results)
    if p.has_liveness and mean([r.liveness for r in results]) < cfg.face_liveness_min_score:
        raise AppError(422, "spoof_suspected", "Tiriklik tekshiruvidan o‘tmadi. Yorug‘ joyda, kameraga to‘g‘ridan qarab qayta urining.")
    best = results[len(results) // 2].embedding
    if any(p.distance(best, r.embedding) > cfg.face_match_max_distance for r in results):
        raise AppError(422, "inconsistent", "Kadrlar bir odamga tegishli emasga o‘xshaydi. Qayta urining.")
    for t, dist in candidates(ctx, p, best):
        if t.employee_id != e.id and dist <= cfg.face_match_max_distance:
            raise conflict("Bu yuz boshqa xodim nomida ro‘yxatdan o‘tgan.", "duplicate_face")
    for t in ctx.db.scalars(select(m.FaceTemplate).where(m.FaceTemplate.employee_id == e.id)):
        ctx.db.delete(t)
    ctx.db.flush()
    ctx.db.add(m.FaceTemplate(org_id=ctx.org.id, employee_id=e.id, embedding=biometric_cipher().encrypt(best), model=p.name.split("+")[0], created_by=ctx.user.id,
                              expires_at=now() + timedelta(days=org_settings(ctx.org).biometric_retention_days)))
    audit.log(ctx, "biometrics.enroll", "employee", e.id, f"{e.full_name}: Face ID shabloni yaratildi (rasm saqlanmadi)")
    ctx.db.commit()
    return {"ok": True}


def mean(xs: list) -> float:
    return sum(xs) / len(xs)


def check_faces(results: list[faceid.Analysis]) -> None:
    for r in results:
        code = "no_face" if r.faces == 0 else "multiple_faces" if r.faces > 1 else r.problem
        if code:
            raise AppError(422, code, MESSAGES[code])


def candidates(ctx: Ctx, p: faceid.FaceProvider, emb: bytes) -> list[tuple[m.FaceTemplate, float]]:
    T = m.FaceTemplate
    rows = ctx.db.scalars(select(T).join(m.Employee, m.Employee.id == T.employee_id)
                          .where(T.org_id == ctx.org.id, T.expires_at > now(), T.model == p.name.split("+")[0], m.Employee.status == "active"))
    pairs = [(t, p.distance(emb, raw)) for t in rows if (raw := decrypt_template(t.embedding))]
    return sorted(pairs, key=lambda x: x[1])


@router.post("/check")
def check(frames: Annotated[list[UploadFile], File()], ctx: Ctx = require("faceid.operate")) -> dict:
    """Terminal: kadrlar → topish → tiriklik → tanish → davomat. Kadrlar diskka yozilmaydi."""
    limiter.check(f"face:{ctx.user.id}", get_settings().face_rate_per_minute)
    p, cfg = ready_provider(ctx), get_settings()
    results = [p.analyze(f) for f in read_frames(frames)]
    att = m.FaceAttempt(org_id=ctx.org.id, provider=p.name, created_by=ctx.user.id, outcome="error")

    def done(outcome: str, **extra) -> dict:
        att.outcome = "accepted" if outcome.startswith("accepted") else outcome
        ctx.db.add(att)
        ctx.db.commit()
        return plain({"outcome": outcome, "message": MESSAGES[outcome], "liveness": float(att.liveness_score) if att.liveness_score is not None else None, **extra})

    for r in results:
        if r.faces != 1 or r.problem:
            return done("no_face" if r.faces == 0 else "multiple_faces" if r.faces > 1 else r.problem)
    if p.has_liveness:
        live = mean([r.liveness for r in results])
        att.liveness_score = Decimal(str(round(live, 4)))
        if live < cfg.face_liveness_min_score:
            return done("spoof_suspected")
    per_frame = [candidates(ctx, p, r.embedding) for r in results]
    if not per_frame[0]:
        return done("no_match")
    best_t, _ = per_frame[0][0]
    dists = [next(d for t, d in pf if t.id == best_t.id) for pf in per_frame]
    att.match_distance = Decimal(str(round(max(dists), 4)))
    # Barcha kadrlar bitta xodimga eng yaqin va chegaradan past bo'lishi shart
    if any(pf[0][0].id != best_t.id for pf in per_frame) or max(dists) > cfg.face_match_max_distance:
        return done("no_match")
    att.employee_id = best_t.employee_id
    payroll.ensure_unlocked(ctx.db, ctx.org.id, today())
    # Passiv tiriklik surat faylini ham "tirik" deb o'tkazishi mumkin (docs/XAVFSIZLIK.md). Shuning uchun yozuv doim menejer tasdig'ini kutadi
    rec, act = attendance.clock(ctx.db, ctx.org, org_settings(ctx.org), best_t.employee_id, at=now(), method="face_id", verified=False)
    att.attendance_id = rec.id
    audit.log(ctx, "faceid.clock", "attendance", rec.id, f"{rec.employee.full_name}: Face ID {'kirish' if act == 'in' else 'chiqish'}")
    return done("accepted_pending", action=act, employee=rec.employee.full_name, at=now(), late_minutes=rec.late_minutes)


@router.get("/attempts")
def attempts(ctx: Ctx = require("attendance.view")) -> list[dict]:
    F = m.FaceAttempt
    return plain([{"id": a.id, "outcome": a.outcome, "employee": a.employee.full_name if a.employee else None, "provider": a.provider, "is_demo": a.is_demo,
                   "liveness": float(a.liveness_score) if a.liveness_score is not None else None, "created_at": a.created_at}
                  for a in ctx.db.scalars(select(F).where(F.org_id == ctx.org.id).order_by(F.created_at.desc()).limit(50))])

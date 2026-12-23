"""Hodisa ↔ hujjat solishtirish.

Tamoyil: natija — menejer uchun signal. Hech qachon hodisani avtomatik yopmaydi.
Faqat ism yoki faqat son mosligi "mos" degan natija bermaydi.
"""
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .. import models as m
from ..timeutil import day_bounds, fmt, local, now

DOC_LABEL = {"outgoing": "Chiqim", "incoming": "Kirim"}


@dataclass
class Result:
    status: str
    summary: str
    missing: list[str] = field(default_factory=list)
    candidates: list[dict] = field(default_factory=list)


def compare(ev: m.Event, doc: m.InventoryDocument, window: timedelta) -> dict[str, str]:
    """Har mezon uchun: match | mismatch | unknown."""
    def tri(known: bool, ok: bool) -> str:
        return "unknown" if not known else ("match" if ok else "mismatch")

    lines = doc.lines
    codes = {ln.product_code.strip().lower() for ln in lines if ln.product_code}
    code = ev.product_code.strip().lower() if ev.product_code else None
    # Mahsulot ma'lum bo'lsa, miqdor faqat shu mahsulot qatorlari bo'yicha solishtiriladi
    relevant = [ln for ln in lines if code and ln.product_code and ln.product_code.strip().lower() == code] or lines
    qty = sum((ln.quantity for ln in relevant), Decimal(0))
    return {
        "direction": tri(ev.direction is not None, ev.direction == doc.doc_type),
        "warehouse": tri(bool(ev.warehouse_id and doc.warehouse_id), ev.warehouse_id == doc.warehouse_id),
        "time": tri(doc.has_time, abs(ev.occurred_at - doc.doc_date) <= window),
        "quantity": tri(ev.object_count is not None and bool(lines), ev.object_count == qty),
        "product": tri(code is not None and bool(codes), code in codes),
        "employee": tri(bool(ev.employee_id and doc.employee_id), ev.employee_id == doc.employee_id),
    }


REQUIRED = ("direction", "warehouse", "time", "quantity", "product")
LABELS = {"direction": "yo‘nalish (kirim/chiqim)", "warehouse": "ombor", "time": "hujjat vaqti",
          "quantity": "kuzatilgan miqdor", "product": "mahsulot kodi", "employee": "xodim"}


def decide(ev: m.Event, docs: list[m.InventoryDocument], window_minutes: int) -> Result:
    window = timedelta(minutes=window_minutes)
    missing = [LABELS[k] for k, v in (("direction", ev.direction), ("warehouse", ev.warehouse_id),
                                      ("quantity", ev.object_count), ("product", ev.product_code)) if v is None]
    scored = []
    for d in docs:
        c = compare(ev, d, window)
        if c["direction"] == "mismatch" or c["warehouse"] == "mismatch" or c["time"] == "mismatch":
            continue
        scored.append((d, c))
    scored.sort(key=lambda x: (-sum(v == "match" for v in x[1].values()), abs(x[0].doc_date - ev.occurred_at)))
    cands = [{"document_id": str(d.id), "number": d.number, "doc_type": d.doc_type, "doc_date": d.doc_date.isoformat(),
              "has_time": d.has_time, "quantity": str(sum((ln.quantity for ln in d.lines), Decimal(0))),
              "responsible": d.employee.full_name if d.employee else d.responsible_name, "criteria": c} for d, c in scored[:5]]

    if ev.direction is None or ev.warehouse_id is None:
        return Result("manual_review", "Avtomatik solishtirish uchun ma’lumot yetarli emas. Qo‘lda tekshiring.", missing, cands)
    if not scored:
        return Result("no_document", f"±{window_minutes} daqiqa ichida mos {DOC_LABEL[ev.direction].lower()} hujjati topilmadi.", missing, [])
    full = [d for d, c in scored if all(c[k] == "match" for k in REQUIRED) and c["employee"] != "mismatch"]
    if len(full) == 1:
        d = full[0]
        return Result("matched", f"{DOC_LABEL[d.doc_type]} №{d.number} bilan barcha asosiy mezonlar mos. Yakuniy qaror — menejerda.", [], cands)
    if len(full) > 1:
        return Result("manual_review", f"{len(full)} ta hujjat bir xil darajada mos. Qo‘lda tanlang.", [], cands)
    # Hech bir nomzod noma'lum mezon tufayli "ehtimol mos" bo'lmasa va barchasida zid mezon bo'lsa — nomuvofiqlik
    if all(c["time"] == "match" and "mismatch" in (c["quantity"], c["product"]) for _, c in scored):
        return Result("mismatch", "Vaqt va ombor bo‘yicha hujjat bor, lekin miqdor yoki mahsulot mos emas.", missing, cands)
    return Result("manual_review", "Nomzod hujjat bor, ammo barcha mezonlarni tekshirib bo‘lmadi. Qo‘lda tasdiqlang.", missing, cands)


def applicable(ev: m.Event) -> bool:
    return ev.category not in ("person_left", "camera_error", "ppe_violation", "fall_detected")


def reconcile(db: Session, ev: m.Event, window_minutes: int) -> Result | None:
    if not applicable(ev):
        ev.recon_status, ev.recon_details = "not_applicable", {}
        return None
    window = timedelta(minutes=window_minutes)
    D = m.InventoryDocument
    day0, day1 = day_bounds(local(ev.occurred_at).date())
    q = (select(D).options(selectinload(D.lines), selectinload(D.employee))
         .where(D.org_id == ev.org_id, D.status == "posted",
                (D.doc_date.between(ev.occurred_at - window, ev.occurred_at + window) & D.has_time)
                | (D.doc_date.between(day0, day1 - timedelta(seconds=1)) & ~D.has_time)))
    if ev.direction:
        q = q.where(D.doc_type == ev.direction)
    res = decide(ev, list(db.scalars(q.limit(200))), window_minutes)
    ev.recon_status, ev.recon_at = res.status, now()
    ev.recon_details = {"summary": res.summary, "missing": res.missing, "candidates": res.candidates,
                        "window_minutes": window_minutes, "checked_at": fmt(ev.recon_at)}
    return res

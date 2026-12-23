"""Moliyaviy tahlil — FAQAT DEMO modul: namunaviy va simulyatsiya qilingan yozuvlar.

Natija = tasdiqlangan daromad − tasdiqlangan xarajat. Bu soddalashtirilgan operatsion natija: soliq, amortizatsiya va foiz xarajatlari kirmaydi.
Uch holat aralashmaydi: ehtimoliy xavf (LossExposure) → tasdiq kutayotgan taklif (pending) → tasdiqlangan zarar (approved). Hisobga faqat oxirgisi kiradi.
Bo'linma natijasida faqat o'ziga to'g'ridan-to'g'ri yozilgan summalar bor; taqsimlanmaganlari alohida qoladi va hech kimga bo'lib berilmaydi.
"""
import uuid
from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import case, func, select, update
from sqlalchemy.orm import Session

from .. import models as m
from ..errors import AppError, conflict, invalid
from ..timeutil import local, now, today
from . import alerts, reconciliation

ZERO, TIYIN = Decimal(0), Decimal("0.01")
INCOME = {"product_sales": "Mahsulot sotuvi", "production": "Ishlab chiqarish", "service": "Xizmat", "other_income": "Boshqa daromad"}
EXPENSE = {"payroll": "Ish haqi", "raw_materials": "Xomashyo", "utilities": "Elektr va kommunal", "logistics": "Transport va logistika", "maintenance": "Ta’mirlash", "equipment": "Uskuna",
           "warehouse_ops": "Ombor xarajatlari", "inventory_loss": "Inventar zarari", "other_expense": "Boshqa operatsion xarajat"}
CATEGORY = {**INCOME, **EXPENSE}
STATUS = {"draft": "Qoralama", "pending": "Tasdiq kutmoqda", "approved": "Tasdiqlangan", "rejected": "Rad etilgan", "reversed": "Storno qilingan"}
ORIGIN = {"manual": "Qo‘lda kiritilgan", "seed": "Tarixiy namuna", "payroll": "Ish haqi davri", "incident": "Kamera hodisasi"}
RESERVED = {"payroll": "Ish haqi xarajati faqat yakunlangan davrdan avtomatik yoziladi. Qo‘lda kiritilsa, ikki marta hisoblanadi.",
            "inventory_loss": "Inventar zarari faqat tasdiqlangan hodisa bo‘yicha taklif orqali yoziladi."}
# amal → (qaysi holatdan, qaysi holatga, audit nomi, izoh majburiymi)
ACTIONS = {"submit": ("draft", "pending", "tasdiqqa yuborildi", False), "withdraw": ("pending", "draft", "qoralamaga qaytarildi", False), "approve": ("pending", "approved", "tasdiqlandi", False),
           "reject": ("pending", "rejected", "rad etildi", True), "reverse": ("approved", "reversed", "storno qilindi", True)}
OPEN_EVENT = ("new", "under_review", "confirmed")


def money(x: Decimal) -> Decimal:
    return x.quantize(TIYIN, ROUND_HALF_UP)


def only_demo(org: m.Organization) -> None:
    if not org.is_demo:
        raise AppError(403, "demo_only", "Moliyaviy tahlil hozircha faqat demo tashkilotda ishlaydi. Haqiqiy bank yoki buxgalteriya ulanmagan.")


def sync_unit(db: Session, w: m.Warehouse) -> None:
    """Har ombor alohida hisobot birligi. Sexlar moliya bo'limida qo'shiladi."""
    u = db.scalars(select(m.FinanceUnit).where(m.FinanceUnit.warehouse_id == w.id)).first()
    if u is None:
        db.add(m.FinanceUnit(org_id=w.org_id, kind="warehouse", name=w.name, warehouse_id=w.id, is_active=w.is_active))
    else:
        u.name, u.is_active = w.name, w.is_active


# ---------- yozuvlar ----------
def next_number(db: Session, org_id: uuid.UUID, count: int = 1) -> int:
    """Navbatdagi raqam; count > 1 bo'lsa shuncha raqamni band qilib, oxirgisini qaytaradi."""
    O = m.Organization
    return db.execute(update(O).where(O.id == org_id).values(finance_counter=O.finance_counter + count).returning(O.finance_counter)).scalar_one()


def check_category(kind: str, category: str) -> None:
    if category not in (INCOME if kind == "income" else EXPENSE):
        raise invalid("category", "Bu turkum tanlangan yozuv turiga mos emas.")


def create(db: Session, org: m.Organization, *, kind: str, category: str, amount: Decimal, entry_date: date, description: str, parts: list[tuple[uuid.UUID | None, Decimal]], user_id: uuid.UUID | None,
           status: str = "draft", origin: str = "manual", number: int | None = None, **kw) -> m.FinanceEntry:
    only_demo(org)
    check_category(kind, category)
    if sum((a for _, a in parts), ZERO) != amount:
        raise ValueError("Taqsimot yig'indisi yozuv summasiga teng emas")
    e = m.FinanceEntry(org_id=org.id, number=number or next_number(db, org.id), kind=kind, category=category, amount=amount, entry_date=entry_date, description=description, status=status, origin=origin, created_by=user_id,
                       basis=kw.pop("basis", {}), version=1, lines=[m.FinanceLine(org_id=org.id, unit_id=u, amount=a) for u, a in parts], **kw)
    if status in ("approved", "rejected"):
        e.decided_by, e.decided_at = e.decided_by or user_id, e.decided_at or now()
    db.add(e)
    if number is None:   # raqami oldindan band qilingan (ommaviy) yozuvlarni chaqiruvchi bir yo'la saqlaydi
        db.flush()
    return e


def act(db: Session, org: m.Organization, e: m.FinanceEntry, action: str, *, user: m.User, note: str | None, version: int | None) -> str:
    """Holatni o'zgartiradi, audit uchun fe'lni qaytaradi. Yozuv qatori chaqiruvchida qulflangan bo'lishi shart."""
    only_demo(org)
    if version is not None and e.version != version:
        raise conflict("Yozuvni boshqa foydalanuvchi o‘zgartirdi. Sahifani yangilab, qayta ko‘ring.", "stale")
    src, dst, verb, need = ACTIONS[action]
    note = (note or "").strip() or None
    if e.status != src:
        raise conflict(f"“{STATUS[e.status]}” holatidagi yozuvga bu amal qo‘llanmaydi.", "bad_transition")
    if need and not note:
        raise invalid("note", "Sababini yozing.")
    if action == "reverse" and e.origin == "payroll":
        raise conflict("Ish haqi yozuvi yakunlangan davrga bog‘langan, alohida storno qilinmaydi.", "payroll_locked")
    if action == "withdraw" and e.origin == "incident":
        raise conflict("Hodisa bo‘yicha taklif tasdiqlanadi yoki rad etiladi.", "bad_transition")
    if action == "approve" and e.event_id:
        ev = db.get(m.Event, e.event_id)
        if not confirmed_loss(ev):
            raise conflict(f"№{ev.number} hodisa qayta ochilgan yoki tasdig‘i olib tashlangan. Avval menejer hodisani tasdiqlasin.", "incident_not_confirmed")
    e.status, e.version = dst, e.version + 1
    if action in ("approve", "reject", "reverse"):
        e.decided_by, e.decided_at, e.decision_note = user.id, now(), note
    if e.event_id and action in ("approve", "reject", "reverse"):
        alerts.push(db, org, "finance", "info", f"Moliyaviy taklif {verb}: {som(e.amount)} so‘m", f"№{(e.basis.get('event') or {}).get('number')} hodisa. {note or ''}".strip(), f"/hodisalar/{e.event_id}", "finance.propose", f"finance:{e.id}:{e.version}")
    db.flush()
    return verb


def qty(x: Decimal) -> str:
    return f"{x.normalize():f}"


def som(x: Decimal) -> str:
    return f"{x:,.0f}".replace(",", " ")


# ---------- ish haqi → xarajat ----------
def post_payroll(db: Session, org: m.Organization, p: m.PayrollPeriod, user_id: uuid.UUID) -> m.FinanceEntry | None:
    """Yakunlangan davr bitta xarajat yozuvi bo'ladi, xodimning bo'linmasi bo'yicha qatorlarga ajraladi. Takror yozishni bazadagi unique indeks ham to'sadi."""
    if not org.is_demo:
        return None
    units = dict(db.execute(select(m.Employee.id, m.Employee.finance_unit_id).where(m.Employee.org_id == org.id)).tuples().all())
    parts: dict[uuid.UUID | None, Decimal] = defaultdict(lambda: ZERO)
    for r in p.records:
        parts[units.get(r.employee_id)] += r.total_amount
    parts = {u: a for u, a in parts.items() if a > 0}
    total = sum(parts.values(), ZERO)
    if not total:
        return None
    return create(db, org, kind="expense", category="payroll", amount=total, entry_date=p.end_date, description=f"Ish haqi: {p.name}, {len(p.records)} xodim", parts=list(parts.items()), user_id=user_id,
                  status="approved", origin="payroll", payroll_period_id=p.id, basis={"payroll": {"id": str(p.id), "name": p.name}})


# ---------- hodisa → xavf → taklif ----------
def confirmed_loss(ev: m.Event) -> bool:
    return ev.status in ("confirmed", "resolved") and ev.confirmed_kind == "inventory_discrepancy"


def _doc(d: m.InventoryDocument, ln: m.DocumentLine) -> dict:
    return {"document_id": d.id, "number": d.number, "doc_type": d.doc_type, "doc_date": d.doc_date, "line_id": ln.id, "product": ln.product_name, "product_code": ln.product_code, "quantity": ln.quantity, "unit": ln.unit, "unit_value": ln.unit_value}


def related_lines(db: Session, ev: m.Event) -> list[dict]:
    """Hodisaga aloqador bo'lishi mumkin bo'lgan hujjat qatorlari: solishtirish nomzodlari va o'sha ombordagi ±2 soatlik hujjatlar."""
    D = m.InventoryDocument
    ids = [uuid.UUID(c["document_id"]) for c in (ev.recon_details or {}).get("candidates", [])] + ([ev.document_id] if ev.document_id else [])
    near = D.doc_date.between(ev.occurred_at - timedelta(hours=2), ev.occurred_at + timedelta(hours=2))
    q = select(D).where(D.org_id == ev.org_id, D.status == "posted", D.id.in_(ids) | (near & (D.warehouse_id == ev.warehouse_id))).order_by(func.abs(func.extract("epoch", D.doc_date - ev.occurred_at))).limit(8)
    return [_doc(d, ln) for d in db.scalars(q) for ln in d.lines]


def suggest(db: Session, ev: m.Event) -> dict | None:
    """Baho faqat miqdor VA namunaviy qiymat ma'lum bo'lsa chiqadi. Odam, transport yoki zona signalining o'zi hech qanday summani bildirmaydi."""
    if ev.object_count is None or not ev.product_code or ev.recon_status == "matched":
        return None
    code = ev.product_code.strip().lower()
    line = next((x for x in related_lines(db, ev) if (x["product_code"] or "").lower() == code and x["unit_value"]), None) if ev.recon_status == "mismatch" else None
    if line:
        diff = abs(ev.object_count - line["quantity"])
        return {**line, "quantity": diff, "amount": money(diff * line["unit_value"]), "text": f"Hujjatda {qty(line['quantity'])}, kuzatuvda {qty(ev.object_count)}. Farq {qty(diff)} {line['unit']}."} if diff else None
    if ev.recon_status != "no_document":
        return None
    D, L = m.InventoryDocument, m.DocumentLine
    row = db.execute(select(D, L).join(L, L.document_id == D.id).where(D.org_id == ev.org_id, D.status == "posted", func.lower(L.product_code) == code, L.unit_value.is_not(None)).order_by(D.doc_date.desc()).limit(1)).first()
    if not row:
        return None
    line = _doc(*row)
    return {**line, "quantity": ev.object_count, "amount": money(ev.object_count * line["unit_value"]),
            "text": f"Bu harakatga hujjat topilmadi. Miqdor kuzatuvdan, birlik qiymati shu mahsulotning №{line['number']} hujjatidan olindi."}


def block_reason(ev: m.Event, exposure: m.LossExposure | None, live: m.FinanceEntry | None) -> str | None:
    if live:
        return "Bu hodisa bo‘yicha amaldagi taklif bor."
    if not exposure:
        return "Avval ehtimoliy xavf bahosini kiriting."
    if not confirmed_loss(ev):
        return "Taklif uchun menejer hodisani “inventar nomuvofiqligi” deb tasdiqlashi kerak."
    return None


def set_exposure(db: Session, org: m.Organization, ev: m.Event, *, quantity: Decimal, unit_value: Decimal | None, line_id: uuid.UUID | None, note: str | None, user_id: uuid.UUID) -> m.LossExposure:
    only_demo(org)
    if not reconciliation.applicable(ev):
        raise conflict("Bu turdagi hodisa tovar harakati bilan bog‘liq emas.", "not_applicable")
    if ev.status not in OPEN_EVENT:
        raise conflict("Yopilgan hodisa bo‘yicha xavf baholanmaydi. Avval uni qayta oching.", "closed")
    if live_entry(db, ev):
        raise conflict("Taklif yuborilgan, bahoni o‘zgartirib bo‘lmaydi.", "proposed")
    doc = line = None
    if line_id:
        row = db.execute(select(m.InventoryDocument, m.DocumentLine).join(m.DocumentLine, m.DocumentLine.document_id == m.InventoryDocument.id).where(m.DocumentLine.id == line_id, m.DocumentLine.org_id == org.id)).first()
        if not row:
            raise invalid("line_id", "Hujjat qatori topilmadi.")
        doc, line = row
    value = line.unit_value if line and line.unit_value else unit_value   # hujjatdagi qiymat qo'lda kiritilganidan ustun
    if value is None:
        raise invalid("unit_value", "Hujjatda qiymat yo‘q. Namunaviy birlik qiymatini kiriting.")
    x = db.scalars(select(m.LossExposure).where(m.LossExposure.event_id == ev.id)).first() or m.LossExposure(org_id=org.id, event_id=ev.id, created_by=user_id)
    x.document_id, x.product = (doc.id, line.product_name) if doc else (None, ev.product_code)
    x.quantity, x.unit_value, x.amount, x.note = quantity, value, money(quantity * value), note
    x.source = "document" if line and line.unit_value else "manual"
    db.add(x)
    db.flush()
    return x


def live_entry(db: Session, ev: m.Event) -> m.FinanceEntry | None:
    F = m.FinanceEntry
    return db.scalars(select(F).where(F.org_id == ev.org_id, F.event_id == ev.id, F.status.in_(["pending", "approved"]))).first()


def propose(db: Session, org: m.Organization, ev: m.Event, *, note: str, user: m.User, status: str = "pending") -> m.FinanceEntry:
    only_demo(org)
    x = db.scalars(select(m.LossExposure).where(m.LossExposure.event_id == ev.id)).first()
    reason = block_reason(ev, x, live_entry(db, ev))
    if reason:
        raise conflict(reason, "cannot_propose")
    unit = db.scalar(select(m.FinanceUnit.id).where(m.FinanceUnit.warehouse_id == ev.warehouse_id)) if ev.warehouse_id else None
    why = db.scalars(select(m.EventHistory).where(m.EventHistory.event_id == ev.id, m.EventHistory.to_status == "confirmed").order_by(m.EventHistory.id.desc()).limit(1)).first()
    basis = {"event": {"id": str(ev.id), "number": ev.number, "title": ev.title, "at": ev.occurred_at.isoformat(), "place": ev.warehouse.name if ev.warehouse else None}, "conclusion": why.note if why else None, "note": note, "source": x.source,
             "document": {"id": str(x.document_id), "number": x.document.number, "doc_type": x.document.doc_type} if x.document else None, "product": x.product, "quantity": f"{qty(x.quantity)}", "unit_value": str(x.unit_value), "proposed_by": user.full_name}
    e = create(db, org, kind="expense", category="inventory_loss", amount=x.amount, entry_date=local(ev.occurred_at).date(), description=f"№{ev.number} hodisa: {x.product or ev.title}, {qty(x.quantity)} birlik", parts=[(unit, x.amount)],
               user_id=user.id, status=status, origin="incident", event_id=ev.id, document_id=x.document_id, basis=basis)
    if status == "pending":
        alerts.push(db, org, "finance", "warning", f"Moliyaviy taklif tasdiq kutmoqda: {som(e.amount)} so‘m", f"№{ev.number} hodisa, {user.full_name} yubordi. {note}", f"/moliya/xarajat?yozuv={e.id}", "finance.manage", f"finance:{e.id}")
    return e


def open_exposures(db: Session, org_id: uuid.UUID) -> list[m.LossExposure]:
    """Hal qilinmagan hodisalar bo'yicha baholar. Taklif ko'rib chiqilgan yoki hodisa yopilgan bo'lsa, xavf ochiq hisoblanmaydi."""
    X, E, F = m.LossExposure, m.Event, m.FinanceEntry
    decided = select(F.id).where(F.event_id == X.event_id, F.status.in_(["pending", "approved", "rejected"])).exists()
    return list(db.scalars(select(X).join(E, E.id == X.event_id).where(X.org_id == org_id, E.status.in_(OPEN_EVENT), ~decided).order_by(E.occurred_at.desc())))


# ---------- hisob-kitob ----------
def _sums():
    F, L = m.FinanceEntry, m.FinanceLine
    return tuple(func.coalesce(func.sum(case((c, L.amount), else_=ZERO)), ZERO) for c in (F.kind == "income", F.kind == "expense", F.category == "payroll", F.category == "inventory_loss"))


def pack(row) -> dict:
    inc, exp, pay, loss = (Decimal(x) for x in row)
    return {"revenue": inc, "expenses": exp, "payroll": pay, "losses": loss, "operating": exp - pay - loss, "net": inc - exp}


def _base(org_id: uuid.UUID, d0: date, d1: date, unit: str | uuid.UUID | None):
    F, L = m.FinanceEntry, m.FinanceLine
    c = [F.org_id == org_id, F.status == "approved", F.entry_date.between(d0, d1)]
    if unit == "none":
        c.append(L.unit_id.is_(None))
    elif unit in ("workshop", "warehouse"):
        c.append(L.unit_id.in_(select(m.FinanceUnit.id).where(m.FinanceUnit.org_id == org_id, m.FinanceUnit.kind == unit)))
    elif unit:
        c.append(L.unit_id == unit)
    return c


def totals(db: Session, org_id: uuid.UUID, d0: date, d1: date, unit=None) -> dict:
    F, L = m.FinanceEntry, m.FinanceLine
    return pack(db.execute(select(*_sums()).select_from(L).join(F, F.id == L.entry_id).where(*_base(org_id, d0, d1, unit))).one())


def by_unit(db: Session, org_id: uuid.UUID, d0: date, d1: date) -> dict[uuid.UUID | None, dict]:
    F, L = m.FinanceEntry, m.FinanceLine
    return {r[0]: pack(r[1:]) for r in db.execute(select(L.unit_id, *_sums()).join(F, F.id == L.entry_id).where(*_base(org_id, d0, d1, None)).group_by(L.unit_id))}


def month_list(d0: date, d1: date) -> list[date]:
    out, y, mo = [], d0.year, d0.month
    while (y, mo) <= (d1.year, d1.month):
        out.append(date(y, mo, 1))
        y, mo = (y + 1, 1) if mo == 12 else (y, mo + 1)
    return out


def monthly(db: Session, org_id: uuid.UUID, d0: date, d1: date, unit=None, split: bool = False) -> dict:
    """Oylar bo'yicha; split=True bo'lsa bo'linma kesimida."""
    F, L = m.FinanceEntry, m.FinanceLine
    mon = func.date_trunc("month", F.entry_date)
    key = [L.unit_id, mon] if split else [mon]
    rows = db.execute(select(*key, *_sums()).select_from(L).join(F, F.id == L.entry_id).where(*_base(org_id, d0, d1, unit)).group_by(*key)).all()
    n = len(key)
    return {(r[0], r[1].date()) if split else r[0].date(): pack(r[n:]) for r in rows}


def categories(db: Session, org_id: uuid.UUID, d0: date, d1: date, unit=None) -> dict[str, list[dict]]:
    F, L = m.FinanceEntry, m.FinanceLine
    rows = db.execute(select(F.kind, F.category, func.sum(L.amount), func.count(F.id.distinct())).select_from(L).join(F, F.id == L.entry_id).where(*_base(org_id, d0, d1, unit)).group_by(F.kind, F.category).order_by(func.sum(L.amount).desc())).all()
    return {k: [{"category": c, "label": CATEGORY[c], "amount": a, "count": n} for kk, c, a, n in rows if kk == k] for k in ("income", "expense")}


def shift_months(d: date, n: int) -> date:
    y, mo = divmod(d.year * 12 + d.month - 1 + n, 12)
    return date(y, mo + 1, min(d.day, monthrange(y, mo + 1)[1]))


def previous(d0: date, d1: date) -> tuple[date, date]:
    """Taqqoslash davri: to'liq oylar bo'lsa oldingi shuncha oy, aks holda oldingi shuncha kun. Joriy oy hali tugamagan bo'lsa, o'tgan oyning shu kunigacha."""
    if d0.day == 1:
        n = (d1.year - d0.year) * 12 + d1.month - d0.month + 1
        full = d1.day == monthrange(d1.year, d1.month)[1]
        end = shift_months(d1.replace(day=1), -n)
        return shift_months(d0, -n), end.replace(day=monthrange(end.year, end.month)[1] if full else min(d1.day, monthrange(end.year, end.month)[1]))
    days = (d1 - d0).days + 1
    return d0 - timedelta(days=days), d0 - timedelta(days=1)


def has_history(db: Session, org_id: uuid.UUID, d: date) -> bool:
    """Taqqoslash davrining boshida yozuv bormi. Bo'lmasa, o'sish foizi chalg'itadi va ko'rsatilmaydi."""
    F = m.FinanceEntry
    first = db.scalar(select(func.min(F.entry_date)).where(F.org_id == org_id, F.status == "approved"))
    return first is not None and first.replace(day=1) <= d


def waiting(db: Session, org_id: uuid.UUID) -> dict:
    F = m.FinanceEntry
    inc = F.event_id.is_not(None)
    r = db.execute(select(F.kind, inc, func.count(), func.sum(F.amount)).where(F.org_id == org_id, F.status == "pending").group_by(F.kind, inc)).all()
    pick = lambda k, inc: next(((n, a) for kk, i, n, a in r if kk == k and i == inc), (0, ZERO))  # noqa: E731
    return {"income": dict(zip(("count", "amount"), pick("income", False))), "expense": dict(zip(("count", "amount"), pick("expense", False))), "losses": dict(zip(("count", "amount"), pick("expense", True)))}


def draft_payroll(db: Session, org_id: uuid.UUID, d0: date, d1: date) -> list[dict]:
    """Yakunlanmagan davrlar: xarajatga kirmagan, lekin foydalanuvchi buni bilishi kerak."""
    P = m.PayrollPeriod
    return [{"id": p.id, "name": p.name, "total": sum((r.total_amount for r in p.records), ZERO)} for p in db.scalars(select(P).where(P.org_id == org_id, P.status == "draft", P.end_date.between(d0, d1)).order_by(P.end_date))]


def summary(db: Session, org: m.Organization) -> dict:
    """Bosh sahifadagi qisqa ko'rinish: joriy oy."""
    d1 = today()
    d0 = d1.replace(day=1)
    xs, w = open_exposures(db, org.id), waiting(db, org.id)
    return {"date_from": d0, "date_to": d1, "totals": totals(db, org.id, d0, d1), "previous": totals(db, org.id, *previous(d0, d1)), "comparable": has_history(db, org.id, previous(d0, d1)[0]), "pending": w["income"]["count"] + w["expense"]["count"] + w["losses"]["count"],
            "exposure": {"count": len(xs), "amount": sum((x.amount for x in xs), ZERO)}}


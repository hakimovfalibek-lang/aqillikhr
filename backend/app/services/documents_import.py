"""CSV/XLSX import (1C hisobotidan eksport). Ustun nomlari o'zbek, rus va ingliz tillarida tanib olinadi."""
import csv
import io
import re
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models as m
from ..errors import AppError
from ..timeutil import TASHKENT

MAX_ROWS = 5000
ALIASES = {
    "doc_type": ("turi", "hujjat turi", "вид документа", "тип документа", "вид", "тип", "type", "doc_type"),
    "number": ("raqam", "raqami", "hujjat raqami", "hujjat №", "номер", "номер документа", "number", "doc_number"),
    "date": ("sana", "hujjat sanasi", "sana va vaqt", "дата", "дата документа", "date", "doc_date"),
    "warehouse": ("ombor", "склад", "warehouse"),
    "product_code": ("mahsulot kodi", "kod", "артикул", "код", "код номенклатуры", "product_code", "sku"),
    "product_name": ("mahsulot", "mahsulot nomi", "номенклатура", "товар", "наименование", "product", "product_name"),
    "quantity": ("miqdor", "soni", "количество", "кол-во", "quantity", "qty"),
    "unit": ("birlik", "o'lchov birligi", "ед. изм.", "единица", "единица измерения", "unit"),
    "responsible": ("mas'ul", "mas'ul xodim", "xodim", "ответственный", "сотрудник", "responsible"),
    "counterparty": ("kontragent", "контрагент", "counterparty"),
    "status": ("holat", "holati", "проведен", "проведён", "статус", "status", "posted"),
}
REQUIRED = {"doc_type": "Turi", "number": "Raqam", "date": "Sana", "product_name": "Mahsulot", "quantity": "Miqdor"}
OUT_WORDS = ("chiqim", "расход", "реализация", "отгрузка", "списание", "outgoing", "out")
IN_WORDS = ("kirim", "приход", "поступление", "incoming", "in")
POSTED = {"posted", "o'tkazilgan", "tasdiqlangan", "проведен", "проведён", "да", "ha", "true", "1", "истина", "yes"}
DRAFT = {"draft", "qoralama", "нет", "yo'q", "false", "0", "ложь", "no", "не проведен", "не проведён"}
CANCEL = {"cancelled", "bekor qilingan", "помечен на удаление", "отменен", "отменён"}


def norm(v: object) -> str:
    return re.sub(r"\s+", " ", str(v if v is not None else "")).strip().lower().translate(
        str.maketrans({"’": "'", "‘": "'", "ʻ": "'", "ʼ": "'"}))


@dataclass
class ParsedDoc:
    doc_type: str
    number: str
    doc_date: datetime
    has_time: bool
    status: str
    warehouse_id: object = None
    warehouse: str | None = None
    employee_id: object = None
    responsible: str | None = None
    counterparty: str | None = None
    lines: list[dict] = field(default_factory=list)
    exists: bool = False


def read_rows(data: bytes, filename: str) -> tuple[str, list[list[object]]]:
    if data[:4] == b"PK\x03\x04":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if sum(i.file_size for i in z.infolist()) > 60 * 1024 * 1024:
                    raise AppError(413, "file_too_large", "XLSX ichidagi ma’lumot juda katta.")
            wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            rows = []
            for r in wb.active.iter_rows(values_only=True):
                rows.append(list(r))
                if len(rows) > MAX_ROWS + 50:
                    break
            wb.close()
            return "xlsx", rows
        except AppError:
            raise
        except Exception as exc:
            raise AppError(422, "bad_file", "XLSX faylni o‘qib bo‘lmadi.") from exc
    if data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise AppError(415, "old_xls", "Eski .xls formati qo‘llanmaydi. Faylni .xlsx yoki .csv qilib saqlang.")
    if b"\x00" in data:
        raise AppError(415, "bad_file", "Faqat CSV yoki XLSX fayl qabul qilinadi.")
    for enc in ("utf-8-sig", "cp1251"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise AppError(422, "bad_encoding", "Fayl kodirovkasini aniqlab bo‘lmadi. UTF-8 qilib saqlang.")
    head = next((ln for ln in text.splitlines() if ln.strip()), "")
    delim = max(";\t,", key=head.count)
    return "csv", [list(r) for r in csv.reader(io.StringIO(text), delimiter=delim)]


def parse_dt(v: object) -> tuple[datetime, bool]:
    if isinstance(v, datetime):
        return v.replace(tzinfo=TASHKENT), v.time() != datetime.min.time()
    if isinstance(v, date):
        return datetime(v.year, v.month, v.day, tzinfo=TASHKENT), False
    s = str(v or "").strip()
    for f, has_time in (("%d.%m.%Y %H:%M:%S", 1), ("%d.%m.%Y %H:%M", 1), ("%Y-%m-%d %H:%M:%S", 1), ("%Y-%m-%dT%H:%M:%S", 1),
                        ("%Y-%m-%d %H:%M", 1), ("%Y-%m-%dT%H:%M", 1), ("%d.%m.%Y", 0), ("%Y-%m-%d", 0)):
        try:
            d = datetime.strptime(s, f).replace(tzinfo=TASHKENT)
            return d, bool(has_time) and d.time() != datetime.min.time()
        except ValueError:
            continue
    raise ValueError(f"Sana tushunarsiz: “{s[:30]}”. Masalan: 22.12.2026 14:30")


def parse_qty(v: object) -> Decimal:
    s = re.sub(r"[\s\u00a0]", "", str(v if v is not None else "")).replace(",", ".")
    try:
        q = Decimal(s)
        if q.is_finite() and 0 < q < Decimal("1e10"):
            return q.quantize(Decimal("0.001"))
    except InvalidOperation:
        pass
    raise ValueError(f"Miqdor noto‘g‘ri: “{str(v)[:20]}”")


def parse_type(v: object) -> str:
    t = norm(v)
    if any(t.startswith(w) for w in OUT_WORDS):
        return "outgoing"
    if any(t.startswith(w) for w in IN_WORDS):
        return "incoming"
    raise ValueError(f"Hujjat turi noma’lum: “{str(v)[:40]}” (Kirim yoki Chiqim)")


def parse_status(v: object, default: str) -> str:
    t = norm(v)
    if t in POSTED:
        return "posted"
    if t in DRAFT:
        return "draft"
    if t in CANCEL:
        return "cancelled"
    if not t:
        return default
    raise ValueError(f"Holat noma’lum: “{str(v)[:30]}”")


def parse(db: Session, org_id, data: bytes, filename: str, default_status: str) -> tuple[str, int, list[ParsedDoc], list[dict]]:
    kind, rows = read_rows(data, filename)
    lookup = {a: k for k, names in ALIASES.items() for a in names}
    header_at, cols = -1, {}
    for i, r in enumerate(rows[:30]):  # 1C hisobotlarida sarlavhadan oldin bir necha qator bo'ladi
        found = {}
        for j, c in enumerate(r):
            key = lookup.get(norm(c))
            if key and key not in found:
                found[key] = j
        if len(found) > len(cols):
            header_at, cols = i, found
    missing = [label for k, label in REQUIRED.items() if k not in cols]
    if missing:
        raise AppError(422, "missing_columns", "Faylda majburiy ustunlar topilmadi: " + ", ".join(missing) + ".")
    body = [(i + 1, r) for i, r in enumerate(rows) if i > header_at and any(str(c or "").strip() for c in r)]
    if len(body) > MAX_ROWS:
        raise AppError(422, "too_many_rows", f"Bitta faylda {MAX_ROWS} qatordan ko‘p bo‘lmasin.")

    whs = {}
    for w in db.scalars(select(m.Warehouse).where(m.Warehouse.org_id == org_id)):
        whs[norm(w.name)] = whs[norm(w.code)] = w
    emps: dict[str, list] = {}
    for e in db.scalars(select(m.Employee).where(m.Employee.org_id == org_id)):
        emps.setdefault(norm(e.full_name), []).append(e)

    docs: dict[tuple, ParsedDoc] = {}
    errors: list[dict] = []
    for line, r in body:
        def cell(k: str):
            j = cols.get(k)
            return r[j] if j is not None and j < len(r) else None

        def txt(k: str, n: int) -> str | None:
            return (str(cell(k) or "").strip() or None) and str(cell(k)).strip()[:n]
        try:
            number = txt("number", 60)
            if not number:
                raise ValueError("Hujjat raqami bo‘sh")
            name = txt("product_name", 200)
            if not name:
                raise ValueError("Mahsulot nomi bo‘sh")
            dtype, (dt, has_time) = parse_type(cell("doc_type")), parse_dt(cell("date"))
            qty, status = parse_qty(cell("quantity")), parse_status(cell("status"), default_status)
            wname = txt("warehouse", 150)
            wh = whs.get(norm(wname)) if wname else None
            if wname and wh is None:
                raise ValueError(f"“{wname}” ombori saytda yo‘q")
            resp = txt("responsible", 150)
            same = emps.get(norm(resp), []) if resp else []
            key = (dtype, number, dt)
            doc = docs.get(key)
            if doc is None:
                doc = docs[key] = ParsedDoc(dtype, number, dt, has_time, status, wh.id if wh else None, wh.name if wh else None,
                                            same[0].id if len(same) == 1 else None, resp, txt("counterparty", 200))
            elif doc.warehouse_id != (wh.id if wh else None):
                raise ValueError("Bitta hujjat qatorlarida ombor har xil")
            doc.lines.append({"product_code": txt("product_code", 80), "product_name": name, "quantity": qty,
                              "unit": txt("unit", 20) or "dona"})
        except ValueError as exc:
            errors.append({"row": line, "message": str(exc)})
    # Xatosi bor hujjat qisman kiritilmasin: xato qator raqami shu hujjatniki bo'lsa, butun hujjat to'xtatiladi
    bad_numbers = {str(r[cols["number"]]).strip() for ln, r in body if ln in {e["row"] for e in errors} and cols["number"] < len(r)}
    for k in [k for k in docs if k[1] in bad_numbers]:
        del docs[k]
    D = m.InventoryDocument
    existing = {(t, n, d) for t, n, d in db.execute(select(D.doc_type, D.number, D.doc_date).where(
        D.org_id == org_id, D.number.in_({k[1] for k in docs})))}
    for k, d in docs.items():
        d.exists = k in existing
    return kind, len(body), list(docs.values()), errors


def commit(db: Session, org_id, user_id, source: str, docs: list[ParsedDoc]) -> int:
    n = 0
    for d in docs:
        if d.exists:
            continue
        db.add(m.InventoryDocument(
            org_id=org_id, warehouse_id=d.warehouse_id, employee_id=d.employee_id, responsible_name=d.responsible,
            counterparty=d.counterparty, doc_type=d.doc_type, number=d.number, doc_date=d.doc_date, has_time=d.has_time,
            status=d.status, source=source, created_by=user_id,
            lines=[m.DocumentLine(org_id=org_id, line_no=i, **ln) for i, ln in enumerate(d.lines, 1)]))
        n += 1
    return n

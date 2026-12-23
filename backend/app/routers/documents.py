import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, Query, UploadFile
from pydantic import BaseModel, Field, StringConstraints, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from .. import audit, models as m
from ..audit import plain
from ..config import get_settings
from ..deps import Ctx, get_owned, require
from ..errors import conflict
from ..listing import Order, Sort, ordered
from ..services import documents_import, storage
from ..timeutil import aware, day_bounds

router = APIRouter(prefix="/documents", tags=["Ombor hujjatlari"])


class LineIn(BaseModel):
    product_code: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] | None = None
    product_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    quantity: Decimal = Field(gt=0, lt=Decimal("1e10"), decimal_places=3)
    unit: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)] = "quti"


class DocumentIn(BaseModel):
    doc_type: Literal["incoming", "outgoing"]
    number: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    doc_date: datetime
    warehouse_id: uuid.UUID
    employee_id: uuid.UUID | None = None
    counterparty: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None
    status: Literal["draft", "posted"] = "posted"
    lines: list[LineIn] = Field(min_length=1, max_length=200)
    _tz = field_validator("doc_date")(lambda v: aware(v))


class DocStatus(BaseModel):
    status: Literal["posted", "cancelled"]


def out(d: m.InventoryDocument, lines: bool = False) -> dict:
    r = {"id": d.id, "doc_type": d.doc_type, "number": d.number, "doc_date": d.doc_date, "has_time": d.has_time, "status": d.status, "source": d.source,
         "warehouse": d.warehouse.name if d.warehouse else None, "responsible": d.employee.full_name if d.employee else d.responsible_name,
         "counterparty": d.counterparty, "line_count": len(d.lines), "total_quantity": sum((x.quantity for x in d.lines), Decimal(0)),
         "first_product": d.lines[0].product_name if d.lines else None}
    if lines:
        r["lines"] = [{"product_code": x.product_code, "product_name": x.product_name, "quantity": x.quantity, "unit": x.unit} for x in d.lines]
    return plain(r)


@router.get("")
def list_docs(ctx: Ctx = require("documents.view"), page: Annotated[int, Query(ge=1, le=10_000)] = 1, doc_type: str | None = None, status: str | None = None,
              warehouse_id: uuid.UUID | None = None, date_from: date | None = None, date_to: date | None = None, q: Annotated[str | None, Query(max_length=80)] = None, sort: Sort = None, order: Order = "desc") -> dict:
    D = m.InventoryDocument
    cond = [D.org_id == ctx.org.id]
    for col, v in ((D.doc_type, doc_type), (D.status, status), (D.warehouse_id, warehouse_id)):
        if v:
            cond.append(col == v)
    if date_from:
        cond.append(D.doc_date >= day_bounds(date_from)[0])
    if date_to:
        cond.append(D.doc_date < day_bounds(date_to)[1])
    if q:
        L = m.DocumentLine
        cond.append(or_(D.number.icontains(q, autoescape=True), D.responsible_name.icontains(q, autoescape=True), D.id.in_(
            select(L.document_id).where(L.org_id == ctx.org.id, L.product_name.icontains(q, autoescape=True)))))
    total = ctx.db.scalar(select(func.count()).select_from(D).where(*cond))
    rows = ctx.db.scalars(select(D).options(selectinload(D.lines)).where(*cond).order_by(*ordered({"date": D.doc_date, "number": D.number, "type": D.doc_type, "status": D.status}, sort, order, D.doc_date.desc())).offset((page - 1) * 25).limit(25))
    return {"total": total, "page": page, "page_size": 25, "items": [out(d) for d in rows]}


@router.get("/imports")
def imports(ctx: Ctx = require("documents.view")) -> list[dict]:
    Im = m.DocumentImport
    return plain([{"id": x.id, "filename": x.filename, "source": x.source, "rows_total": x.rows_total, "created_count": x.created_count, "skipped_count": x.skipped_count,
                   "error_count": len(x.errors), "created_at": x.created_at} for x in ctx.db.scalars(select(Im).where(Im.org_id == ctx.org.id).order_by(Im.created_at.desc()).limit(20))])


@router.post("", status_code=201)
def create(data: DocumentIn, ctx: Ctx = require("documents.manage")) -> dict:
    get_owned(ctx, m.Warehouse, data.warehouse_id, "Ombor")
    emp = get_owned(ctx, m.Employee, data.employee_id, "Xodim") if data.employee_id else None
    d = m.InventoryDocument(org_id=ctx.org.id, **data.model_dump(exclude={"lines"}), responsible_name=emp.full_name if emp else None, source="demo" if ctx.org.is_demo else "manual",
                            created_by=ctx.user.id, lines=[m.DocumentLine(org_id=ctx.org.id, line_no=i, **x.model_dump()) for i, x in enumerate(data.lines, 1)])
    ctx.db.add(d)
    ctx.db.flush()
    audit.log(ctx, "document.create", "document", d.id, f"Hujjat qo‘lda kiritildi: №{d.number}")
    ctx.db.commit()
    return out(d, True)


@router.post("/import")
def import_file(ctx: Ctx = require("documents.manage"), file: UploadFile = File(), dry_run: bool = Form(True), default_status: Literal["draft", "posted"] = Form("posted")) -> dict:
    """dry_run=true — faqat tekshiradi. Bir faylni qayta yuklash dublikat yaratmaydi."""
    name = (file.filename or "fayl")[-200:]
    data = storage.read_limited(file.file, get_settings().max_import_mb, "file")
    kind, rows, docs, errors = documents_import.parse(ctx.db, ctx.org.id, data, name, default_status)
    created = 0
    if not dry_run:
        created = documents_import.commit(ctx.db, ctx.org.id, ctx.user.id, kind, docs)
        im = m.DocumentImport(org_id=ctx.org.id, filename=name, source=kind, rows_total=rows, created_count=created, skipped_count=sum(d.exists for d in docs),
                              errors=errors[:200], created_by=ctx.user.id)
        ctx.db.add(im)
        ctx.db.flush()
        audit.log(ctx, "document.import", "document_import", im.id, f"Import: {name} — {created} ta hujjat", {"xatolar": len(errors)})
        ctx.db.commit()
    return plain({"dry_run": dry_run, "source": kind, "rows": rows, "created": created, "new": sum(not d.exists for d in docs), "existing": sum(d.exists for d in docs),
                  "errors": errors[:100], "error_count": len(errors),
                  "preview": [{"doc_type": d.doc_type, "number": d.number, "doc_date": d.doc_date, "has_time": d.has_time, "status": d.status, "warehouse": d.warehouse,
                               "responsible": d.responsible, "exists": d.exists, "lines": len(d.lines), "quantity": sum((x["quantity"] for x in d.lines), Decimal(0))} for d in docs[:50]]})


@router.get("/{did}")
def get_doc(did: uuid.UUID, ctx: Ctx = require("documents.view")) -> dict:
    d = get_owned(ctx, m.InventoryDocument, did, "Hujjat")
    evs = ctx.db.scalars(select(m.Event).where(m.Event.org_id == ctx.org.id, m.Event.document_id == d.id)) if ctx.can("events.view") else []
    return {**out(d, True), "events": plain([{"id": e.id, "number": e.number, "title": e.title, "status": e.status} for e in evs])}


@router.post("/{did}/status")
def set_status(did: uuid.UUID, data: DocStatus, ctx: Ctx = require("documents.manage")) -> dict:
    d = get_owned(ctx, m.InventoryDocument, did, "Hujjat", lock=True)
    if d.source == "onec":
        raise conflict("1C’dan kelgan hujjat holati faqat 1C’da o‘zgartiriladi.", "onec_owned")
    if d.status == "cancelled" or d.status == data.status:
        raise conflict("Hujjat holatini bunday o‘zgartirib bo‘lmaydi.")
    diff = audit.apply(d, {"status": data.status})
    audit.log(ctx, "document.status", "document", d.id, f"Hujjat №{d.number}: {data.status}", diff)
    ctx.db.commit()
    return get_doc(did, ctx)

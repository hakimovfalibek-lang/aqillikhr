"""1C:Enterprise adapteri (standart OData interfeysi).

HOLAT: faqat soxta HTTP server bilan sinalgan. Haqiqiy 1C bazasi, manzil va login berilmaguncha
"ulangan" deb ko'rsatilmaydi: UI holati faqat check_connection() natijasidan olinadi.
Hujjat/maydon nomlari 1C konfiguratsiyasiga bog'liq — onec_mapping.json orqali beriladi, kodda taxmin qilinmaydi.
"""
import json
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Protocol

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models as m
from ..config import get_settings
from ..errors import AppError
from ..timeutil import TASHKENT

GUID = re.compile(r"^[0-9a-fA-F-]{36}$")


class OneCAdapter(Protocol):
    def check_connection(self) -> dict[str, Any]: ...
    def fetch_documents(self, since: datetime) -> list[dict[str, Any]]: ...


class ODataAdapter:
    def __init__(self, url: str, user: str, password: str, mapping: dict[str, Any], transport: httpx.BaseTransport | None = None):
        self.mapping = mapping
        self.client = httpx.Client(base_url=url.rstrip("/") + "/", auth=(user, password), timeout=20, transport=transport,
                                   headers={"Accept": "application/json"})
        self._refs: dict[tuple[str, str], dict] = {}

    def _get(self, path: str, **params: str) -> dict[str, Any]:
        try:
            r = self.client.get(path, params={"$format": "json", **params})
            r.raise_for_status()
            return r.json()
        except httpx.HTTPStatusError as exc:
            code = exc.response.status_code
            text = {401: "1C login yoki parol noto‘g‘ri", 404: "1C manzili yoki hujjat nomi topilmadi"}.get(code, f"1C xatosi: HTTP {code}")
            raise AppError(502, "onec_http", text) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise AppError(502, "onec_unreachable", f"1C serveriga ulanib bo‘lmadi ({type(exc).__name__}).") from exc

    def check_connection(self) -> dict[str, Any]:
        published = {x.get("name") for x in self._get("").get("value", [])}
        wanted = {d["entity"] for d in self.mapping.get("documents", [])}
        absent = sorted(wanted - published)
        if absent:
            raise AppError(502, "onec_mapping", "1C ulandi, lekin quyidagi hujjatlar nashr qilinmagan: " + ", ".join(absent))
        return {"entities": len(published), "documents": sorted(wanted)}

    def _ref(self, catalog: str | None, key: str | None) -> dict:
        if not catalog or not key or not GUID.match(key) or set(key) <= {"0", "-"}:
            return {}
        if (catalog, key) not in self._refs:
            self._refs[catalog, key] = self._get(f"{catalog}(guid'{key}')", **{"$select": "Code,Description"})
        return self._refs[catalog, key]

    def fetch_documents(self, since: datetime) -> list[dict[str, Any]]:
        out = []
        stamp = since.astimezone(TASHKENT).strftime("%Y-%m-%dT%H:%M:%S")
        for spec in self.mapping.get("documents", []):
            rows = self._get(spec["entity"], **{"$filter": f"Date ge datetime'{stamp}'"}).get("value", [])
            for row in rows:
                lines = []
                for ln in row.get(spec["lines"], []):
                    product = self._ref(spec.get("product_catalog"), ln.get(spec["line_product"]))
                    try:
                        qty = Decimal(str(ln.get(spec["line_quantity"])))
                    except InvalidOperation:
                        continue
                    if qty > 0:
                        lines.append({"product_code": (product.get("Code") or "").strip() or None,
                                      "product_name": product.get("Description") or "Noma’lum mahsulot", "quantity": qty})
                out.append({"external_id": row["Ref_Key"], "doc_type": spec["doc_type"], "number": row["Number"].strip(),
                            "doc_date": datetime.fromisoformat(row["Date"]).replace(tzinfo=TASHKENT), "posted": bool(row.get("Posted")),
                            "deleted": bool(row.get("DeletionMark")), "lines": lines,
                            "warehouse": self._ref(spec.get("warehouse_catalog"), row.get(spec.get("warehouse", ""))).get("Description")})
        return out


def configured_for(org: m.Organization) -> bool:
    s = get_settings()
    return bool(s.onec_odata_url and s.onec_org_slug == org.slug and not org.is_demo)


def build_adapter() -> ODataAdapter:
    s = get_settings()
    try:
        mapping = json.loads(s.onec_mapping_file.read_text("utf-8"))
    except (OSError, ValueError) as exc:
        raise AppError(503, "onec_mapping_missing", "onec_mapping.json topilmadi yoki noto‘g‘ri. onec_mapping.example.json asosida tayyorlang.") from exc
    return ODataAdapter(s.onec_odata_url, s.onec_user, s.onec_password, mapping)


def sync(db: Session, org: m.Organization, adapter: OneCAdapter, since: datetime) -> dict[str, int]:
    """Takroriy ishga tushirish xavfsiz: external_id bo'yicha yangilanadi, dublikat yaratilmaydi."""
    D = m.InventoryDocument
    whs = {w.name.strip().lower(): w.id for w in db.scalars(select(m.Warehouse).where(m.Warehouse.org_id == org.id))}
    created = updated = 0
    for d in adapter.fetch_documents(since):
        status = "cancelled" if d["deleted"] else "posted" if d["posted"] else "draft"
        doc = db.scalars(select(D).where(D.org_id == org.id, D.external_id == d["external_id"])).first()
        if doc is None:
            doc = db.scalars(select(D).where(D.org_id == org.id, D.doc_type == d["doc_type"], D.number == d["number"],
                                             D.doc_date == d["doc_date"])).first()
        if doc is None:
            doc = D(org_id=org.id, source="onec", doc_type=d["doc_type"])
            db.add(doc)
            created += 1
        else:
            updated += 1
        doc.external_id, doc.number, doc.doc_date, doc.has_time, doc.status = d["external_id"], d["number"], d["doc_date"], True, status
        doc.warehouse_id = whs.get((d["warehouse"] or "").strip().lower())
        doc.lines = [m.DocumentLine(org_id=org.id, line_no=i, unit="dona", **ln) for i, ln in enumerate(d["lines"], 1)]
        db.flush()
    return {"created": created, "updated": updated}

"""docs/API.md, docs/openapi.json va docs/BAZA.md ni koddan yaratadi: cd backend && python tools/hujjat.py"""
import json
import pkgutil
import re
import sys
from pathlib import Path

BACK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACK))

from fastapi.routing import APIRoute  # noqa: E402

from app.db import Base  # noqa: E402
from app.main import app as web  # noqa: E402
from app import routers  # noqa: E402
from app.permissions import ALL, ROLE_LABELS, ROLE_PERMISSIONS  # noqa: E402

DOCS = BACK.parent / "docs"
# Nomidan bilinmaydigan amallar izohi
IZOH = {
    "GET /api/health": "Server va baza ishlayotganini tekshirish", "POST /auth/login": "Kirish. 5 ta xato urinishdan keyin 15 daqiqa bloklanadi", "GET /auth/me": "Foydalanuvchi, rol, ruxsatlar, CSRF tokeni",
    "POST /auth/switch-org": "Boshqa tashkilotga o'tish (a'zo bo'lsa)", "POST /auth/password": "Parolni almashtirish, qolgan sessiyalar yopiladi", "POST /users": "Vaqtinchalik parol bir marta qaytadi",
    "GET /users/assignable": "Mas'ul qilib belgilash mumkin bo'lganlar", "GET /audit-logs": "Audit jurnali", "GET /dashboard": "Ko'rsatkichlar. Bo'limlar rolga qarab qaytadi",
    "GET /cameras/{cid}/snapshot": "Oxirgi kadr", "GET /events": "Filtrlar: status, severity, recon, camera_id, warehouse_id, date_from, date_to, q, page", "POST /events/{eid}/status": "Holatni o'zgartirish, `version` majburiy",
    "POST /events/{eid}/recheck": "Hujjatlar bilan qayta solishtirish", "POST /events/{eid}/document": "Hujjatni qo'lda biriktirish yoki uzish", "GET /events/{eid}/evidence/{vid}": "Rasm yoki klip. Ochilgani auditga yoziladi",
    "POST /employees/{eid}/rates": "Yangi soatlik stavka (sanadan boshlab)", "GET /attendance/board": "Bugungi holat", "POST /attendance/clock": "Hozir kirish yoki chiqishni qo'lda qayd etish",
    "POST /attendance": "O'tgan kunni sabab bilan kiritish", "PUT /attendance/{aid}": "Tuzatish. Eski qiymat tarixda qoladi", "POST /attendance/{aid}/verify": "Tasdiqlash yoki rad etish",
    "GET /face/status": "Modul tayyormi, tiriklik modeli bormi", "POST /face/enroll/{eid}": "Yuzni ro'yxatga olish. Rasm saqlanmaydi", "POST /face/check": "Tiriklik, tanish, davomat", "POST /documents/import": "CSV/XLSX. `dry_run=true` bo'lsa faqat tekshiradi",
    "POST /payroll/periods": "Davr yaratish va hisoblash", "POST /payroll/periods/{pid}/recalculate": "Qayta hisoblash (qoralama bo'lsa)", "POST /payroll/periods/{pid}/finalize": "Yakunlash. Keyin o'zgarmaydi. To'lov bajarilmaydi",
    "POST /bot/notifications/lease": "Navbatdagi xabarlarni olish", "POST /bot/heartbeat": "Bot tirik. Ruxsat etilgan chatlar qaytadi", "POST /integrations/keys": "Kalit faqat shu javobda to'liq ko'rinadi",
    "GET /cameras/{cid}/stream": "Jonli kadr va qutilar oqimi (60 soniyalik sessiya)", "GET /monitoring": "Signallar, bugungi ko'rsatkichlar, AI holati", "GET /alerts": "Bildirishnomalar: kind, severity, unread", "POST /alerts/read": "O'qilgan deb belgilash (faqat o'ziga)",
    "GET /archive": "Dalili bor hodisalar", "GET /reconciliation": "Kuzatilgan harakat va hujjat yonma-yon", "GET /warehouses/overview": "Omborlar holati", "GET /reports/events.xlsx": "`scope=incidents` bo'lsa faqat tekshiruv talab qilganlari",
    "POST /ingest/live": "Jonli holat va kadr. Javobda kimdir ko'rayotgani", "GET /ingest/config": "Kamera sozlamasi va zonalari", "POST /attendance/verify-many": "Bir nechta yozuvni birga tasdiqlash", "POST /demo/event": "Demo hodisa ssenariysi",
    "POST /cameras/{cid}/zones": "Zona qo'shish: ko'pburchak 0..1 ulushda", "POST /integrations/onec/check": "1C ga haqiqiy ulanish sinovi", "POST /integrations/onec/sync": "1C hujjatlarini olish", "POST /integrations/telegram/link-code": "15 daqiqalik bir martalik kod",
}


def scopes(dep) -> list[str]:
    out = []
    for cell in getattr(dep.call, "__closure__", None) or ():
        v = cell.cell_contents
        out += [x for x in (v if isinstance(v, tuple) else (v,)) if isinstance(x, str) and (x in ALL or x in ("ingest", "bot"))]
    for d in dep.dependencies:
        out += scopes(d)
    return list(dict.fromkeys(out))


def main() -> None:
    mods = [getattr(routers, x.name) for x in pkgutil.iter_modules(routers.__path__)]
    routes = {(next(iter(r.methods)), "/api/v1" + r.path): r for x in mods for r in x.router.routes if isinstance(r, APIRoute)}
    spec, groups, n = web.openapi(), {}, 0
    for path, ops in spec["paths"].items():
        for method, op in ops.items():
            n += 1
            r = routes.get((method.upper(), path))
            who = scopes(r.dependant) if r else []
            lock = "ochiq" if path in ("/api/health", "/api/v1/auth/login") else " + ".join(f"kalit: `{x}`" if x in ("ingest", "bot") else f"`{x}`" for x in who) or "kirgan foydalanuvchi"
            key = f"{method.upper()} {path.removeprefix('/api/v1')}"
            text = op["summary"] if r and r.summary else IZOH.get(key, "")
            groups.setdefault((op.get("tags") or ["Boshqa"])[0], []).append(f"| {method.upper()} | `{path.removeprefix('/api/v1')}` | {lock} | {text} |")
    out = [f"# API ma'lumotnomasi\n\nKoddan avtomatik yaratilgan (`python tools/hujjat.py`). Jami {n} ta amal. Prefiks: `/api/v1` (`/api/health` bundan mustasno).",
           "Server `ENVIRONMENT=development` bo'lganda interaktiv hujjat: `/api/docs`. Productionda u o'chiq.\n",
           "- **Sayt:** `aq_session` HttpOnly cookie. O'zgartiruvchi so'rovlarda `X-CSRF-Token` (qiymati `/auth/me` javobida).",
           "- **Qurilmalar:** `X-API-Key`. `ingest` kaliti faqat hodisa yuboradi, `bot` kaliti faqat bot navbati bilan ishlaydi.",
           '- **Xato shakli:** `{"error": {"code": "...", "message": "o\'zbekcha matn", "fields": {"maydon": "sabab"}}}`',
           "- Boshqa tashkilot yozuvi doim `404` qaytaradi. Hodisa holatini o'zgartirishda `version` yuboriladi, eskirgan bo'lsa `409 stale`.",
           "- **Holat kodlari:** `401` kirilmagan, `403` ruxsat yo'q yoki CSRF, `404` yo'q yoki begona, `409` holat to'qnashuvi, `413` katta fayl, `415` fayl turi, `422` maydon xatosi, `429` ko'p urinish, `503` baza javob bermayapti (`Retry-After` bilan).",
           "- **Takrorlash:** `GET` ni xavfsiz qayta yuborish mumkin. Qurilma hodisasini ham: `Idempotency-Key` bir xil bo'lsa bitta yozuv qoladi. Boshqa yozish so'rovlarini avtomatik takrorlamang.",
           "- To'liq sxema: [openapi.json](openapi.json). v1.0 bilan moslik `backend/tests/test_contract.py`da tekshiriladi: 92 ta eski amal saqlangan.\n"]
    for g, rows in groups.items():
        out += [f"\n## {g}\n", "| Usul | Yo'l | Ruxsat | Izoh |", "|---|---|---|---|", *rows]
    out += ["\n## Rollar va ruxsatlar\n", "| Ruxsat | " + " | ".join(ROLE_LABELS.values()) + " |", "|---" * (len(ROLE_LABELS) + 1) + "|"]
    out += [f"| `{p}` | " + " | ".join("✓" if p in ROLE_PERMISSIONS[r] else "" for r in ROLE_LABELS) + " |" for p in sorted(ALL)]
    (DOCS / "openapi.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1, sort_keys=True) + "\n", "utf-8")   # muzlatilgan shartnoma, tests/test_contract.py solishtiradi
    (DOCS / "API.md").write_text("\n".join(out) + "\n", "utf-8")

    t = Base.metadata.sorted_tables
    out = [f"# Ma'lumotlar bazasi sxemasi\n\nKoddan avtomatik yaratilgan (`python tools/hujjat.py`). {len(t)} ta jadval, PostgreSQL. Migratsiyalar: `backend/alembic/versions`.\n",
           "Biznes jadvallarining hammasida `org_id` bor va har so'rov shu bilan cheklanadi. Vaqt `timestamptz` (UTC), pul `numeric`.\n"]
    for x in t:
        doc = next((m.class_.__doc__ for m in Base.registry.mappers if m.local_table is x and m.class_.__doc__), None)
        out += [f"\n## {x.name}\n", *( [doc.strip() + "\n"] if doc and not doc.startswith(x.name) else []), "| Ustun | Turi | Majburiy | Bog'lanish |", "|---|---|---|---|"]
        for c in x.columns:
            fk = ", ".join(f"→ `{f.target_fullname}`" + (f" ({f.ondelete})" if f.ondelete else "") for f in c.foreign_keys)
            typ = re.sub(r"\s+", " ", str(c.type.compile(dialect=__import__("sqlalchemy.dialects.postgresql", fromlist=["x"]).dialect())))
            out.append(f"| `{c.name}`{' (PK)' if c.primary_key else ''} | {typ} | {'' if c.nullable else 'ha'} | {fk} |")
        uq = [", ".join(c.name for c in k.columns) for k in x.constraints if type(k).__name__ == "UniqueConstraint"] + [", ".join(str(getattr(e, "name", e)) for e in i.expressions) + " (shartli)" * bool(i.dialect_options["postgresql"]["where"] is not None) for i in x.indexes if i.unique]
        if uq:
            out.append("\nTakrorlanmas: " + "; ".join(f"`{u}`" for u in uq))
    (DOCS / "BAZA.md").write_text("\n".join(out) + "\n", "utf-8")
    print(f"API.md: {n} amal, BAZA.md: {len(t)} jadval")


if __name__ == "__main__":
    main()

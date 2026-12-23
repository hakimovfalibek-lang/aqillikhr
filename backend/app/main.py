import logging
import threading
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, InterfaceError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeout
from starlette.exceptions import HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .config import get_settings
from .db import SessionLocal
from .errors import AppError
from .i18n import Til, TilJSON
from .routers import archive, attendance, auth, bot, cameras, dashboard, demo, documents, employees, events, faceid, finance, ingest, integrations, monitoring, org, payroll, reports
from .services import retention, watchdog
from .services.reports import jobs

log = logging.getLogger("aqillik")
cfg = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    stop = threading.Event()
    if cfg.auto_retention:
        retention.start(stop)
    watchdog.start(stop)
    jobs.start(stop)
    yield
    stop.set()


app = FastAPI(default_response_class=TilJSON, title="Aqillik HR API", version="3.0.0", lifespan=lifespan, docs_url=None if cfg.is_production else "/api/docs", redoc_url=None,
              openapi_url=None if cfg.is_production else "/api/openapi.json",
              description="Ombor nazorati va davomat. Sayt: cookie-sessiya + X-CSRF-Token. Qurilmalar: X-API-Key.")
if cfg.allowed_hosts != "*":
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[h.strip() for h in cfg.allowed_hosts.split(",")])

CSP = ("default-src 'self'; img-src 'self' blob: data:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; font-src 'self'; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'")


def err(status: int, code: str, message: str, fields: dict | None = None) -> JSONResponse:
    return TilJSON({"error": {"code": code, "message": message, "fields": fields or {}}}, status)


class BodyLimit:
    """So'rov hajmi: Content-Length bo'lmasa (chunked) ham kelayotgan baytlar sanaladi, disk vaqtinchalik fayl bilan to'lib qolmaydi."""

    def __init__(self, app, limit: int):
        self.app, self.limit = app, limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        got = 0

        async def counted():
            nonlocal got
            msg = await receive()
            got += len(msg.get("body", b""))
            if got > self.limit:
                raise HTTPException(413)
            return msg
        await self.app(scope, counted, send)


BODY_LIMIT = (cfg.max_video_mb + cfg.max_image_mb + 2) * 1024 * 1024
app.add_middleware(BodyLimit, limit=BODY_LIMIT)


@app.middleware("http")
async def headers(request: Request, call_next):
    if int(request.headers.get("content-length") or 0) > BODY_LIMIT:
        return err(413, "too_large", "So‘rov hajmi juda katta.")
    r = await call_next(request)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["X-Frame-Options"] = "DENY"
    r.headers["Referrer-Policy"] = "same-origin"
    r.headers["Permissions-Policy"] = "camera=(self), microphone=(), geolocation=()"
    if not request.url.path.startswith("/api/docs"):
        r.headers["Content-Security-Policy"] = CSP
    if request.url.path.startswith("/api/"):
        r.headers.setdefault("Cache-Control", "no-store")
    if cfg.is_production:
        r.headers["Strict-Transport-Security"] = "max-age=31536000"
    return r


app.add_middleware(Til)   # eng tashqi qatlam: xato javoblari ham tanlangan tilda


@app.exception_handler(AppError)
async def on_app_error(_: Request, e: AppError) -> JSONResponse:
    return err(e.status, e.code, e.message, e.fields)


UZ = {"missing": "To‘ldirilishi shart.", "string_too_short": "Juda qisqa.", "string_too_long": "Juda uzun.", "string_pattern_mismatch": "Ruxsat etilmagan belgi bor.",
      "decimal_max_places": "Kasr xonalari juda ko‘p.", "uuid_parsing": "Noto‘g‘ri identifikator.", "literal_error": "Ruxsat etilgan qiymatlardan birini tanlang."}


@app.exception_handler(RequestValidationError)
async def on_validation(_: Request, e: RequestValidationError) -> JSONResponse:
    fields = {}
    for x in e.errors():
        name = str(x["loc"][-1]) if x["loc"] else "so‘rov"
        t = x["type"]
        fields[name] = UZ.get(t) or ("Qiymat ruxsat etilgan chegaradan tashqarida." if "than" in t else "Qiymat noto‘g‘ri formatda.")
    return err(422, "validation_error", "Ma’lumotlarni tekshiring: " + ", ".join(fields), fields)


@app.exception_handler(IntegrityError)
async def on_integrity(_: Request, e: IntegrityError) -> JSONResponse:
    code = getattr(e.orig, "sqlstate", None)
    if code == "23505":
        return err(409, "duplicate", "Bunday yozuv allaqachon mavjud (kod, nom yoki raqam takrorlangan).")
    if code == "23503":
        return err(409, "in_use", "Yozuv boshqa ma’lumotlar bilan bog‘langan.")
    log.error("integrity error sqlstate=%s", code)
    return err(422, "constraint", "Ma’lumot qoidalarga mos emas.")


@app.exception_handler(OperationalError)
@app.exception_handler(InterfaceError)
@app.exception_handler(PoolTimeout)
async def on_db_down(request: Request, e: Exception) -> JSONResponse:
    """Baza javob bermayapti: bu mijoz xatosi emas va o'tkinchi. 503 — brauzer va qurilmalar xavfsiz qayta urinadi."""
    log.error("database unavailable %s %s: %s", request.method, request.url.path, type(e).__name__)   # matnida ulanish satri bo'lishi mumkin, yozilmaydi
    r = err(503, "db_unavailable", "Ma’lumotlar bazasi vaqtincha javob bermayapti. Bir ozdan keyin qayta urinib ko‘ring.")
    r.headers["Retry-After"] = "5"
    return r


@app.exception_handler(HTTPException)
async def on_http(_: Request, e: HTTPException) -> JSONResponse:
    return err(e.status_code, "http_error", {404: "Manzil topilmadi.", 405: "Bu amal qo‘llanmaydi.", 413: "So‘rov hajmi juda katta."}.get(e.status_code, "So‘rov bajarilmadi."))


@app.exception_handler(Exception)
async def on_crash(request: Request, e: Exception) -> JSONResponse:
    ref = uuid.uuid4().hex[:8]
    log.exception("unhandled ref=%s %s %s", ref, request.method, request.url.path)
    return err(500, "internal", f"Serverda kutilmagan xato. Kod: {ref}")


for r in (auth, archive, monitoring, org, dashboard, cameras, ingest, events, employees, attendance, faceid, documents, payroll, finance, reports, bot, integrations, demo):
    app.include_router(r.router, prefix="/api/v1")


@app.get("/api/health", tags=["Tizim"])
def health() -> dict:
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
    return {"status": "ok"}


# Yig'ilgan frontend (npm run build) shu serverdan tarqatiladi — alohida veb-server shart emas
if (cfg.frontend_dist / "index.html").is_file():
    app.mount("/assets", StaticFiles(directory=cfg.frontend_dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        if path.startswith("api/"):
            raise HTTPException(404)
        f = (cfg.frontend_dist / path).resolve()
        if path and f.is_relative_to(cfg.frontend_dist.resolve()) and f.is_file():
            return FileResponse(f)
        return FileResponse(cfg.frontend_dist / "index.html", headers={"Cache-Control": "no-cache"})

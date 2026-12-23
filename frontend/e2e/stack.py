"""E2E muhiti (Playwright shu faylni ishga tushiradi).

Haqiqiy: PostgreSQL, backend, yig'ilgan frontend, bot.py, kamera.py (haqiqiy model). Soxta: faqat Telegram serveri.
Boshqaruv porti (E2E_CONTROL) testlarga jarayonlarni yoqish, o'chirish va Telegramga kelgan xabarni ko'rish imkonini beradi.
"""
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ILDIZ = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ILDIZ / "bot" / "tests"))
os.environ.setdefault("TEST_DATABASE_URL", "postgresql+psycopg://aqillik:aqillik_dev@127.0.0.1:5433/aqillik_test_e2e")
from muhit import BACK, BOT, PY, Muhit, port  # noqa: E402
from soxta_telegram import SoxtaTelegram  # noqa: E402

PAROL = "Sinov-parol-123"


class E2E(Muhit):
    def __init__(self, tmp: Path):
        self.tmp, self.bp, self.ep, tp = tmp, int(os.environ.get("E2E_PORT", 8790)), port(), port()
        self.tg, self.jarayon, self.back, self.kam = SoxtaTelegram(tp), None, None, None
        self.env = {**os.environ, "BOT_TOKEN": "123456:SINOV", "KIRISH_KODI": "eski-kod", "API_KEY": "kamera-kaliti", "BOT_PORT": str(self.ep), "TELEGRAM_API_BASE": f"http://127.0.0.1:{tp}",
                    "PYTHONPATH": str(BOT), "PYTHONUNBUFFERED": "1", "AQILLIK_API_URL": f"http://127.0.0.1:{self.bp}"}
        kalit = subprocess.run([PY, "-c", "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"], capture_output=True, text=True, check=True).stdout.strip()
        self.benv = {**os.environ, "DATABASE_URL": os.environ["TEST_DATABASE_URL"], "STORAGE_DIR": str(tmp / "st"), "PUBLIC_URL": "https://hr.example.uz", "BIOMETRIC_KEY": kalit, "PYTHONPATH": ""}
        run = lambda *a, **e: subprocess.run([PY, *a], cwd=BACK, env={**self.benv, "AQ_PASSWORD": PAROL, **e}, check=True, stdout=sys.stderr)  # noqa: E731
        run("-c", "from sqlalchemy import text; from app.db import engine\nwith engine.begin() as c: c.execute(text('DROP SCHEMA public CASCADE; CREATE SCHEMA public'))")
        run("-m", "alembic", "upgrade", "head")
        for nom, email in (("Navoiy Logistika", "ega@navoiy.uz"), ("Rol sinovi", "ega@rol.uz"), ("Yuz sinovi", "ega@yuz.uz")):
            run("-m", "app.cli", "create-org", "--name", nom, "--email", email, "--full-name", "Sardor Aliyev")
        # Taqdimot va zona sinovlari yozuvlarni o'zgartiradi, shuning uchun har biriga alohida demo tashkilot
        for nom, email in (("Demo Ombor", "demo@aqillik.uz"), ("Taqdimot Ombor", "taqdimot@aqillik.uz"), ("Zona Ombor", "zona@aqillik.uz"), ("Hisobot Ombor", "hisobot@aqillik.uz"), ("Til Ombor", "til@aqillik.uz")):
            run("-m", "app.cli", "seed-demo", "--name", nom, "--email", email)
        self.sayt_on()

    def kamera_on(self) -> None:
        from test_kamera import video
        video(self.tmp / "k.mp4", bosh=20, odam=300)
        self.kam = subprocess.Popen([sys.executable, str(BOT / "kamera.py")], cwd=self.tmp, stdout=sys.stderr, env={**self.env, "KAMERA_URL": str(self.tmp / "k.mp4"), "KAMERA_NOMI": "Ombor A",
                                    "BOT_EVENT_URL": f"http://127.0.0.1:{self.ep}/event", })

    def yop(self) -> None:
        if self.kam:
            self.kam.kill()
        super().yop()

    def amal(self, yol: str, d: dict):
        if yol == "/bot":
            self.env |= {"AQILLIK_BOT_KEY": d["bot"], "AQILLIK_INGEST_KEY": d["ingest"]}
            return self.bot_on()
        if yol == "/bot-qayta":
            self.bot_off()
            return self.bot_on()
        if yol == "/kamera":
            return self.kamera_on()
        if yol == "/kamera-ochir":
            self.kam.kill()
            self.kam.wait()
            return None
        if yol == "/hodisa":
            return self.kamera(**d).json()
        if yol == "/telegram":
            return [{k: v for k, v in x.items() if k != "rasm"} | {"rasm": len(x["rasm"] or b""), "fayl": x["fayl"] and x["fayl"][0]} for x in self.tg.xabarlar]
        if yol == "/yoz":
            return self.tg.yoz(d["chat"], d["matn"])
        if yol == "/tugma":
            return self.tg.tugma(d["chat"], d["id"], d["data"])
        if yol == "/backend-ochir":
            return self.sayt_off()
        if yol == "/backend-yoq":
            return self.sayt_on()
        raise KeyError(yol)


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="aqillik-e2e-") as t:
        e = E2E(Path(t))
        qulf = threading.Lock()

        class H(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                self._j(200, {"ok": True})

            def do_POST(self):  # noqa: N802
                d = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                try:
                    with qulf:
                        self._j(200, e.amal(self.path, d))
                except Exception as x:  # noqa: BLE001 (xato testga matn bo'lib boradi)
                    self._j(500, {"xato": f"{type(x).__name__}: {x}"})

            def _j(self, st: int, v) -> None:
                b = json.dumps(v).encode()
                self.send_response(st)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def log_message(self, *_):
                pass
        srv = ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("E2E_CONTROL", 8791))), H)
        signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown).start())
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            e.yop()


if __name__ == "__main__":
    main()

"""Sinov muhiti: haqiqiy backend + haqiqiy bot.py + PostgreSQL; faqat Telegram serveri soxta."""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import requests
from soxta_telegram import SoxtaTelegram

BOT = Path(__file__).resolve().parent.parent
BACK = BOT.parent / "backend"
PY = os.environ.get("BACKEND_PYTHON", sys.executable)
DBURL = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://aqillik:aqillik_dev@127.0.0.1:5433/aqillik_test_bot")
assert "aqillik_test" in DBURL
JPG = bytes.fromhex("ffd8ffe000104a46494600010100000100010000ffdb004300080606070605080707070909080a0c140d0c0b0b0c1912130f141d1a1f1e1d1a1c1c20242e2720222c231c1c2837292c30313434341f27393d38323c2e333432ffc0000b080001000101011100ffc4001f0000010501010101010100000000000000000102030405060708090a0bffc400b5100002010303020403050504040000017d01020300041105122131410613516107227114328191a1082342b1c11552d1f02433627282090a161718191a25262728292a3435363738393a434445464748494a535455565758595a636465666768696a737475767778797a838485868788898a92939495969798999aa2a3a4a5a6a7a8a9aab2b3b4b5b6b7b8b9bac2c3c4c5c6c7c8c9cad2d3d4d5d6d7d8d9dae1e2e3e4e5e6e7e8e9eaf1f2f3f4f5f6f7f8f9faffda0008010100003f00fbd3ffd9")


def port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def kut(shart, soniya=15, izoh=""):
    t = time.time() + soniya
    while time.time() < t:
        if r := shart():
            return r
        time.sleep(0.1)
    raise AssertionError(f"Kutilgan holat bo'lmadi: {izoh}")


class Muhit:
    def __init__(self, tmp: Path, sayt: bool = True, pauza: int = 0):
        """pauza: takrorga qarshi pauza, soniya. Har hodisa alohida xabar bo'lishini tekshiradigan sinovlarda 0."""
        self.tmp, self.bp, self.ep, tp = tmp, port(), port(), port()
        self.tg = SoxtaTelegram(tp)
        self.jarayon, self.back = None, None
        self.env = {**os.environ, "BOT_TOKEN": "123456:SINOV", "KIRISH_KODI": "eski-kod", "API_KEY": "kamera-kaliti", "BOT_PORT": str(self.ep), "TELEGRAM_API_BASE": f"http://127.0.0.1:{tp}", "PYTHONPATH": str(BOT), "PYTHONUNBUFFERED": "1"}
        self.benv = {**os.environ, "DATABASE_URL": DBURL, "STORAGE_DIR": str(tmp / "st"), "FACEID_PROVIDER": "off", "PUBLIC_URL": "https://hr.example.uz", "AQ_PASSWORD": "Sinov-parol-123", "PYTHONPATH": ""}
        if sayt:
            subprocess.run([PY, "-c", "from sqlalchemy import text; from app.db import engine\nwith engine.begin() as c: c.execute(text('DROP SCHEMA public CASCADE; CREATE SCHEMA public'))"], cwd=BACK, env=self.benv, check=True)
            subprocess.run([PY, "-m", "alembic", "upgrade", "head"], cwd=BACK, env=self.benv, check=True)
            subprocess.run([PY, "-m", "app.cli", "create-org", "--name", "Sinov ombor", "--email", "ega@sinov.uz", "--full-name", "Ega Sinov"], cwd=BACK, env=self.benv, check=True)
            self.sayt_on()
            self.s = requests.Session()
            r = self.api("POST", "/auth/login", email="ega@sinov.uz", password="Sinov-parol-123")
            self.s.headers["X-CSRF-Token"] = r["csrf_token"]
            org = self.api("GET", "/organization")
            self.api("PUT", "/organization", name=org["name"], settings={"alert_pause_seconds": pauza})
            w = self.api("POST", "/warehouses", code="A", name="Ombor A", work_start="00:00", work_end="00:01", work_days=[1])  # deyarli doim ish vaqtidan tashqari
            self.api("POST", "/cameras", code="CAM-1", name="Ombor A", warehouse_id=w["id"])
            self.env |= {"AQILLIK_API_URL": f"http://127.0.0.1:{self.bp}", "AQILLIK_BOT_KEY": self.api("POST", "/integrations/keys", name="bot", scope="bot")["key"],
                         "AQILLIK_INGEST_KEY": self.api("POST", "/integrations/keys", name="kam", scope="ingest")["key"]}

    def api(self, usul, yol, **body):
        r = self.s.request(usul, f"http://127.0.0.1:{self.bp}/api/v1{yol}", json=body or None, timeout=10)
        assert r.status_code < 400, r.text
        return r.json()

    def sayt_on(self):
        self.back = subprocess.Popen([PY, "-m", "uvicorn", "app.main:app", "--port", str(self.bp), "--log-level", "warning"], cwd=BACK, env=self.benv)

        def tayyor():
            try:
                return requests.get(f"http://127.0.0.1:{self.bp}/api/health", timeout=1).ok
            except requests.RequestException:
                return False
        kut(tayyor, 20, "backend")

    def sayt_off(self):
        self.back.terminate()
        self.back.wait(10)

    def bot_on(self):
        self.jarayon = subprocess.Popen([sys.executable, str(BOT / "bot.py")], cwd=self.tmp, env=self.env)

        def tayyor():
            try:
                return requests.post(f"http://127.0.0.1:{self.ep}/event", timeout=1).status_code == 401
            except requests.RequestException:
                return False
        kut(tayyor, 15, "bot")

    def bot_off(self):
        self.jarayon.terminate()
        self.jarayon.wait(10)

    def kamera(self, matn="Odam paydo bo'ldi (1 kishi)", kalit=None, **kw):
        """O'zgartirilmagan kamera.py yuboradigan so'rov shakli."""
        return requests.post(f"http://127.0.0.1:{self.ep}/event", headers={"X-API-Key": "kamera-kaliti", **({"Idempotency-Key": kalit} if kalit else {})},
                             data={"kamera": "Ombor A", "matn": matn, **kw}, files={"rasm": ("kadr.jpg", JPG, "image/jpeg")}, timeout=30)

    def ulash(self, chat):
        self.tg.yoz(chat, "/start " + self.api("POST", "/integrations/telegram/link-code")["code"])
        kut(lambda: any(x["chat_id"] == chat and "Ulandingiz: Ega Sinov" in x["matn"] for x in self.tg.xabarlar), izoh="ulanish")
        self.tg.xabarlar.clear()

    def yop(self):
        for p in (self.jarayon, self.back):
            if p and p.poll() is None:
                p.terminate()
                p.wait(10)

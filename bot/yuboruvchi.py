"""kamera.py uchun yordamchi: hodisalarni fon oqimida yuborish, holat (heartbeat) va qisqa klip.

Asosiy sikl hech qachon tarmoqni kutib qolmaydi.
"""
import json
import os
import queue
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from collections import deque
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import cv2
import numpy as np
import requests

from detektor import ISHONCH
from tahlil import SINFLAR, Kuzatuvchi, ZonaNazorati, guruh

TZ = timezone(timedelta(hours=5))
BOT_URL = os.getenv("BOT_EVENT_URL", "http://127.0.0.1:8080/event")
SAYT = os.getenv("AQILLIK_API_URL", "").rstrip("/")
SAYT_KALIT = os.getenv("AQILLIK_INGEST_KEY", "")
KLIP = os.getenv("KLIP", "1") == "1"
KLIP_OLDIN, KLIP_KEYIN, KLIP_FPS = 4.0, 6.0, 10
RASM_CHEGARA = 4_500_000   # sayt 5 MB gacha qabul qiladi


def hozir() -> str:
    return datetime.now(TZ).isoformat()


def rasmga(kadr) -> bytes | None:
    """JPEG. Juda katta kadr (4K) kichraytiriladi, dalil yo'qolmaydi."""
    while True:
        ok, j = cv2.imencode(".jpg", kadr)
        if not ok or len(j) <= RASM_CHEGARA:
            return j.tobytes() if ok else None
        kadr = cv2.resize(kadr, None, fx=0.7, fy=0.7, interpolation=cv2.INTER_AREA)


class Oqim:
    """Kameradan kadr olish. Jonli manbada (RTSP, USB) alohida oqim uzluksiz o'qiydi va faqat ENG YANGI kadr qoladi:
    kompyuter sekin bo'lsa kadrlar tashlab ketiladi, lekin hodisa kechikmaydi. Video faylda kadrlar ketma-ket olinadi."""

    def __init__(self, manba):
        self.cap = cv2.VideoCapture(manba)
        self.jonli = isinstance(manba, int) or "://" in str(manba)
        self.kadr, self.vaqt, self.yopildi = None, 0.0, False
        self.yangi = threading.Condition()
        if self.jonli:
            threading.Thread(target=self._oqi, daemon=True).start()

    def _oqi(self) -> None:
        while not self.yopildi:
            ok, k = self.cap.read()
            with self.yangi:
                self.kadr, self.vaqt = (k, time.time()) if ok else (None, 0.0)
                self.yopildi = self.yopildi or not ok
                self.yangi.notify()
        self.cap.release()   # cap'ni faqat shu oqim yopadi

    def oqi(self):
        """(kadr, olingan vaqti) yoki (None, 0) — aloqa uzilgan yoki 10 soniya kadr kelmagan."""
        if not self.jonli:
            ok, k = self.cap.read()
            return (k, time.time()) if ok else (None, 0.0)
        with self.yangi:
            self.yangi.wait_for(lambda: self.kadr is not None or self.yopildi, 10)
            k, v, self.kadr = self.kadr, self.vaqt, None
            return k, v

    def yop(self) -> None:
        self.yopildi = True
        if not self.jonli:
            self.cap.release()


class Yuboruvchi:
    def __init__(self, nomi: str):
        self.nomi = nomi
        self.navbat: queue.Queue = queue.Queue(maxsize=200)
        self.tasma: deque = deque()          # (vaqt, jpeg) — oxirgi soniyalar
        self.kutilayotgan: list[dict] = []   # davomi yozilayotgan kliplar
        self.oxirgi_kadr, self.oxirgi_vaqt, self.xato = None, 0.0, None
        self.kadrlar: deque = deque(maxlen=100)
        self.ffmpeg = shutil.which("ffmpeg") if KLIP and SAYT else None
        if KLIP and SAYT and not self.ffmpeg:
            print("ffmpeg topilmadi: hodisaga faqat rasm biriktiriladi.")
        threading.Thread(target=self._ishchi, daemon=True).start()
        if SAYT:
            threading.Thread(target=self._holat, daemon=True).start()

    # --- Kamera siklidan chaqiriladi ---
    def kadr(self, k) -> None:
        t = time.time()
        self.oxirgi_kadr, self.oxirgi_vaqt, self.xato = k, t, None
        self.kadrlar.append(t)
        if self.ffmpeg and (not self.tasma or t - self.tasma[-1][0] >= 1 / KLIP_FPS):
            h, w = k.shape[:2]
            kichik = cv2.resize(k, (960, int(h * 960 / w) // 2 * 2)) if w > 960 else k[: h // 2 * 2, : w // 2 * 2]
            j = cv2.imencode(".jpg", kichik, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()
            self.tasma.append((t, j))
            while self.tasma and t - self.tasma[0][0] > KLIP_OLDIN:
                self.tasma.popleft()
            for x in self.kutilayotgan[:]:
                if t < x["tugash"] + 1:  # kamera uzilib qaytgan bo'lsa, uzilishdan keyingi kadr klipga kirmaydi
                    x["kadrlar"].append((t, j))
                if t >= x["tugash"]:
                    self.kutilayotgan.remove(x)
                    threading.Thread(target=self._klip, args=(x,), daemon=True).start()

    def uzildi(self, sabab: str) -> None:
        self.xato = sabab

    def hodisa(self, matn: str, kadr, ishonch: float | None = None, model: str | None = None, vaqt: float | None = None, qoshimcha: dict | None = None) -> None:
        d = {"kamera": self.nomi, "matn": matn, "vaqt": datetime.fromtimestamp(vaqt or time.time(), TZ).isoformat()}
        if ishonch is not None and model:
            d |= {"ishonch": f"{ishonch:.4f}", "model": model}
        d |= qoshimcha or {}
        x = {"maydon": d, "rasm": rasmga(kadr), "kalit": "cam-" + uuid.uuid4().hex, "id": None,
             "kadrlar": list(self.tasma), "tugash": time.time() + KLIP_KEYIN, "tayyor": threading.Event()}
        if self.ffmpeg:
            self.kutilayotgan.append(x)
        try:
            self.navbat.put_nowait(x)
        except queue.Full:
            print("Navbat to'lgan, hodisa yo'qoldi:", matn)

    # --- Fon oqimlari ---
    def _ishchi(self) -> None:
        while True:
            x, kut = self.navbat.get(), 2
            while not self._yubor(x):
                time.sleep(kut)
                kut = min(kut * 2, 60)
            x["tayyor"].set()

    def _yubor(self, x: dict) -> bool:
        """Avval bot (mavjud yo'l). Bot ishlamasa — to'g'ridan-to'g'ri saytga. Kalit bir xil, dublikat bo'lmaydi."""
        yollar = [(BOT_URL, os.environ["API_KEY"])]
        if SAYT and SAYT_KALIT:
            yollar.append((SAYT + "/api/v1/ingest/events", SAYT_KALIT))
        for url, kalit in yollar:
            try:
                r = requests.post(url, headers={"X-API-Key": kalit, "Idempotency-Key": x["kalit"]}, data=x["maydon"] | {"qurilma_vaqti": hozir()},
                                  files={"rasm": ("kadr.jpg", x["rasm"], "image/jpeg")} if x["rasm"] else None, timeout=25)
                if r.status_code < 300:
                    j = r.json()
                    x["id"] = j.get("hodisa_id") or j.get("id")
                    return True
                print("Qabul qilinmadi:", url, r.status_code, r.text[:200])
                if r.status_code == 422:
                    return True  # maydonlar yaroqsiz, qayta yuborish foydasiz (vaqt va rasm sababli rad etilmaydi)
            except (requests.RequestException, ValueError) as e:
                print("Yuborilmadi:", url, type(e).__name__)
        return False

    def fps(self) -> float:
        k = [t for t in list(self.kadrlar) if t > time.time() - 15]
        return (len(k) - 1) / (k[-1] - k[0]) if len(k) > 1 and k[-1] > k[0] else 0.0

    def _holat(self) -> None:
        while True:
            yangi = time.time() - self.oxirgi_vaqt < 15
            ish = yangi and not self.xato
            d = {"kamera": self.nomi, "ishlayapti": str(ish).lower(), "qurilma_vaqti": hozir()}
            f = None
            if ish:
                d["fps"] = f"{self.fps():.1f}"
                k = self.oxirgi_kadr
                h, w = k.shape[:2]
                ok, j = cv2.imencode(".jpg", cv2.resize(k, (640, max(1, int(h * 640 / w)))), [cv2.IMWRITE_JPEG_QUALITY, 70])
                f = {"kadr": ("kadr.jpg", j.tobytes(), "image/jpeg")} if ok else None
            else:
                d["xato"] = self.xato or "Kameradan kadr kelmayapti"
            try:
                r = requests.post(SAYT + "/api/v1/ingest/heartbeat", headers={"X-API-Key": SAYT_KALIT}, data=d, files=f, timeout=15)
                if r.status_code >= 400:
                    print("Holat qabul qilinmadi:", r.status_code, r.text[:200])
            except requests.RequestException as e:
                print("Holat yuborilmadi:", type(e).__name__)
            time.sleep(20 if ish else 10)

    def _klip(self, x: dict) -> None:
        k = x["kadrlar"]
        davom = k[-1][0] - k[0][0] if len(k) > 1 else 0
        if davom < 1 or not x["tayyor"].wait(600) or not x["id"]:
            return
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "klip.mp4")
            # Haqiqiy o'rtacha tezlik bilan yoziladi: video vaqti real vaqtga teng
            p = subprocess.run([self.ffmpeg, "-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", f"{(len(k) - 1) / davom:.3f}", "-i", "-",
                                "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out], input=b"".join(j for _, j in k), capture_output=True)
            if p.returncode:
                print("Klip yaratilmadi:", p.stderr.decode(errors="replace")[:200])
                return
            for i in range(5):
                try:
                    with open(out, "rb") as fh:
                        r = requests.post(f"{SAYT}/api/v1/ingest/events/{x['id']}/video", headers={"X-API-Key": SAYT_KALIT}, files={"video": ("klip.mp4", fh, "video/mp4")}, timeout=60)
                    if r.status_code < 500:
                        return
                except requests.RequestException:
                    pass
                time.sleep(5 * (i + 1))


RANG = {"person": (250, 139, 167), "vehicle": (238, 211, 34), "zona": (68, 68, 239)}   # BGR, saytdagi ranglar bilan bir xil
NOM = {"person": "Odam", "bicycle": "Velosiped", "car": "Yengil avtomobil", "motorcycle": "Mototsikl", "bus": "Avtobus", "truck": "Yuk mashinasi"}
TRANSPORT_ORALIQ = 20.0    # soniya: ketma-ket mashinalar har biri alohida xabar bo'lmasin
JONLI_KADR = 1 / 8         # tomoshabin bor paytda soniyasiga 8 kadrgacha


def manba_nomi(manba) -> str:
    """Saytga ko'rsatiladigan manba. Login va parol HECH QACHON yuborilmaydi."""
    if isinstance(manba, int):
        return f"USB kamera {manba}"
    u = urlsplit(str(manba))
    return f"{u.scheme}://{u.hostname}{f':{u.port}' if u.port else ''}{u.path}"[:200] if u.scheme and u.hostname else "video fayl"


class Nazorat:
    """Saytdagi sozlamaga ko'ra transport va zona hodisalari hamda jonli kadr. Sayt bo'lmasa hech narsa o'zgarmaydi.

    Tarmoq ishlari alohida oqimda: sekin sayt kamera siklini to'xtatmaydi.
    """

    def __init__(self, yub: Yuboruvchi, nomlar: dict, model_nomi: str, manba):
        self.yub, self.model_nomi, self.manba = yub, model_nomi, manba_nomi(manba)
        self.mavjud = {i: n for i, n in SINFLAR.items() if nomlar.get(i) == n}    # faqat yuklangan model haqiqatan biladigan sinflar
        self.sinflar, self.ishonch, self.zonalar = [0], ISHONCH, []
        self.kuz, self.zona, self.transport = Kuzatuvchi(), ZonaNazorati([]), -1e9
        self.treklar, self.oxirgi, self.oldin = [], None, set()
        self.sessiya = requests.Session()
        if SAYT and SAYT_KALIT:
            threading.Thread(target=self._sozlama, daemon=True).start()
            threading.Thread(target=self._jonli, daemon=True).start()

    # --- Kamera siklidan ---
    def kadr(self, natija: list[tuple], kadr, vaqt: float, ms: float) -> None:
        self.treklar = self.kuz.yangila(natija, vaqt)
        self.oxirgi = (kadr, vaqt, self.qutilar(), ms)
        for v in self.zona.yangila(self.treklar, vaqt):
            z = next(z for z in self.zonalar if z["id"] == v["zona"])
            qoida = "zonasiga kirdi" if v["yonalish"] == "enter" else "zonasidan chiqdi"
            self.yub.hodisa(f"{NOM[v['sinf']]} “{z['name']}” {qoida}", self.rasm(kadr, z), v["ishonch"], self.model_nomi, vaqt,
                            self.maydonlar("zone_breach", v["sinf"], v["trek"]) | {"zona_id": z["id"]})
        for k in self.treklar:
            if guruh(k.sinf) == "vehicle" and k.id not in self.oldin and vaqt - k.boshi >= 0.4:
                self.oldin.add(k.id)
                if vaqt - self.transport >= TRANSPORT_ORALIQ:
                    self.transport = vaqt
                    self.yub.hodisa(f"{NOM[k.sinf]} aniqlandi", self.rasm(kadr), k.ishonch, self.model_nomi, vaqt, self.maydonlar("vehicle_detected", k.sinf, k.id))

    def qutilar(self) -> list[dict]:
        return [{"track": k.id, "label": k.sinf, "confidence": round(k.ishonch, 3), "box": [round(v, 4) for v in k.quti]} for k in self.treklar]

    def maydonlar(self, turi: str, sinf: str = "person", trek: int | None = None) -> dict:
        if not SAYT:
            return {}
        if trek is None:
            trek = next((k.id for k in self.treklar if k.sinf == sinf), None)
        return {"turi": turi, "obyekt": sinf, "qutilar": json.dumps(self.qutilar())} | ({"trek": str(trek)} if trek is not None else {})

    def rasm(self, kadr, zona: dict | None = None):
        """Dalil kadri: ustida aynan shu lahzadagi qutilar va buzilgan zona."""
        k = kadr.copy()
        h, w = k.shape[:2]
        q = max(2, w // 480)
        if zona:
            p = np.array([[int(x * w), int(y * h)] for x, y in zona["polygon"]], np.int32)
            ust = k.copy()
            cv2.fillPoly(ust, [p], RANG["zona"])
            k = cv2.addWeighted(ust, 0.28, k, 0.72, 0)
            cv2.polylines(k, [p], True, RANG["zona"], q)
        for t in self.treklar:
            x, y, bw, bh = (int(v) for v in (t.quti[0] * w, t.quti[1] * h, t.quti[2] * w, t.quti[3] * h))
            rang = RANG[guruh(t.sinf)]
            cv2.rectangle(k, (x, y), (x + bw, y + bh), rang, q)
            cv2.putText(k, f"{t.sinf} #{t.id} {t.ishonch:.2f}", (x + 4, max(18, y - 6)), cv2.FONT_HERSHEY_SIMPLEX, w / 1900 + 0.2, rang, max(1, q - 1), cv2.LINE_AA)
        return k

    # --- Fon oqimlari ---
    def _sozlama(self) -> None:
        eski = None
        while True:
            try:
                r = requests.get(SAYT + "/api/v1/ingest/config", headers={"X-API-Key": SAYT_KALIT}, params={"kamera": self.yub.nomi}, timeout=15)
                if r.ok and r.text != eski:
                    eski, s = r.text, r.json()
                    self.sinflar = [i for i, n in self.mavjud.items() if s["odam" if n == "person" else "transport"]] or [0]
                    self.ishonch, self.zonalar, self.zona = s["ishonch"], s["zonalar"], ZonaNazorati(s["zonalar"])
                    print(f"Saytdan sozlama olindi: {len(self.zonalar)} ta zona, sinflar: {', '.join(SINFLAR[i] for i in self.sinflar)}")
                elif not r.ok:
                    print("Sozlama olinmadi:", r.status_code, r.text[:150])
            except (requests.RequestException, ValueError, KeyError) as e:
                print("Sozlama olinmadi:", type(e).__name__)
            time.sleep(10)

    def _jonli(self) -> None:
        kuzatilmoqda, yuborilgan = False, 0.0
        while True:
            x = self.oxirgi
            if x is None or x[1] == yuborilgan:
                time.sleep(0.03)
                continue
            kadr, yuborilgan, qutilar, ms = x
            h, w = kadr.shape[:2]
            meta = {"t": yuborilgan, "boxes": qutilar, "fps": round(self.yub.fps(), 1), "inference_ms": round(ms, 1), "model": self.model_nomi, "classes": list(self.mavjud.values()), "width": w, "height": h, "source": self.manba}
            f = None
            if kuzatilmoqda:
                k = cv2.resize(kadr, (960, int(h * 960 / w)), interpolation=cv2.INTER_AREA) if w > 960 else kadr
                ok, j = cv2.imencode(".jpg", k, [cv2.IMWRITE_JPEG_QUALITY, 72])
                f = {"kadr": ("k.jpg", j.tobytes(), "image/jpeg")} if ok else None
            try:
                r = self.sessiya.post(SAYT + "/api/v1/ingest/live", headers={"X-API-Key": SAYT_KALIT}, data={"kamera": self.yub.nomi, "meta": json.dumps(meta)}, files=f, timeout=10)
                kuzatilmoqda = r.ok and r.json()["kuzatilmoqda"]
                time.sleep(JONLI_KADR if kuzatilmoqda else 1.5 if r.ok else 10)
            except (requests.RequestException, ValueError, KeyError):
                kuzatilmoqda = False
                time.sleep(5)

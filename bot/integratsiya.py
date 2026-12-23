"""Aqillik HR sayti (backend) bilan bog'lanish. AQILLIK_API_URL bo'lmasa bot.py avvalgidek mustaqil ishlaydi.

Vazifalar:
- /event hodisasini backendga uzatish; backend javob bermasa — mahalliy navbatda saqlab, keyin yuborish
- backend navbatidagi xabarlarni Telegramga yetkazish va natijasini qaytarish
- Telegram tugmalari va buyruqlarini backendga uzatish
"""
import asyncio
import json
import os
import sqlite3
import time
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import aiohttp
from aiogram import Bot, F, Router
from aiogram.exceptions import (TelegramAPIError, TelegramBadRequest, TelegramForbiddenError, TelegramNetworkError, TelegramRetryAfter,
                                TelegramServerError, TelegramUnauthorizedError)
from aiogram.filters import Command
from aiogram.types import BufferedInputFile, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, ReplyParameters

from tillar import m as matn_

VERSIYA = "1.3"
DOIMIY_XATO = ("chat not found", "bot was blocked", "user is deactivated", "kicked")
SAYT_RADI = (409, 413, 415, 422)     # qayta yuborish foydasiz; qolgan xatolar (kalit, manzil, sayt o'chiq) tuzalishi mumkin
TZ = timezone(timedelta(hours=5))
HOLAT_KODI = {"new": "n", "under_review": "u"}


class SaytXatosi(Exception):
    def __init__(self, status: int, matn: str, qoshimcha: dict | None = None):
        super().__init__(matn)
        self.status, self.matn, self.qoshimcha = status, matn, qoshimcha or {}


class Sayt:
    def __init__(self, url: str, bot_key: str, ingest_key: str, db: sqlite3.Connection):
        self.url, self.bot_key, self.ingest_key, self.db = url.rstrip("/") + "/api/v1", bot_key, ingest_key, db
        self.http: aiohttp.ClientSession | None = None
        self.telegram_ok, self.telegram_xato, self.username = False, None, None
        db.execute("CREATE TABLE IF NOT EXISTS navbat(kalit TEXT PRIMARY KEY, maydonlar TEXT, rasm BLOB, yuborilgan INTEGER, xato TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS yetkazilgan(id TEXT PRIMARY KEY, message_id INTEGER, vaqt REAL)")
        db.execute("CREATE TABLE IF NOT EXISTS ruxsat(chat_id INTEGER PRIMARY KEY)")
        db.execute("CREATE TABLE IF NOT EXISTS til(chat_id INTEGER PRIMARY KEY, kod TEXT)")
        # Qaysi hodisa qaysi chatga ketgani: sayt sekin javob berganda bitta hodisa ikki marta yuborilmasin
        db.execute("CREATE TABLE IF NOT EXISTS ketgan(kalit TEXT, chat_id INTEGER, message_id INTEGER, vaqt REAL, PRIMARY KEY(kalit, chat_id))")
        db.commit()

    @classmethod
    def muhitdan(cls, db: sqlite3.Connection) -> "Sayt | None":
        url = os.getenv("AQILLIK_API_URL", "").strip()
        if not url:
            return None
        return cls(url, os.environ["AQILLIK_BOT_KEY"], os.environ["AQILLIK_INGEST_KEY"], db)

    async def _so_rov(self, usul: str, yo_l: str, kalit: str | None = None, xom: bool = False, sarlavha: dict | None = None, **kw):
        if self.http is None:
            self.http = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20))
        try:
            async with self.http.request(usul, self.url + yo_l, headers={"X-API-Key": kalit or self.bot_key, **(sarlavha or {})}, **kw) as r:
                if r.status >= 400:
                    try:
                        xato = (await r.json())["error"]
                        matn, qoshimcha = xato["message"], xato.get("fields")
                    except Exception:
                        matn, qoshimcha = f"HTTP {r.status}", None
                    raise SaytXatosi(r.status, matn, qoshimcha)
                return await r.read() if xom else await r.json()
        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            raise SaytXatosi(0, f"Sayt javob bermadi ({type(e).__name__})") from e

    # --- Hodisalar ---
    async def hodisa(self, maydonlar: dict[str, str], rasm: bytes | None, kalit: str) -> dict:
        f = aiohttp.FormData()
        f.add_field("qurilma_vaqti", datetime.now(TZ).isoformat())   # sayt soat farqini shundan biladi
        for k, v in maydonlar.items():
            f.add_field(k, v)
        if rasm:
            f.add_field("rasm", rasm, filename="kadr.jpg", content_type="image/jpeg")
        return await self._so_rov("POST", "/ingest/events", self.ingest_key, sarlavha={"Idempotency-Key": kalit}, data=f)

    def navbatga(self, maydonlar: dict[str, str], rasm: bytes | None, kalit: str, rad: str | None = None) -> None:
        self.db.execute("INSERT OR IGNORE INTO navbat VALUES(?,?,?,?,?)", (kalit, json.dumps(maydonlar), rasm, 0, rad))
        self.db.commit()

    def ketdi(self, kalit: str | None, chat_id: int, message_id: int) -> None:
        if kalit:
            self.db.execute("INSERT OR REPLACE INTO ketgan VALUES(?,?,?,?)", (kalit, chat_id, message_id, time.time()))
            self.db.commit()

    def ketganmi(self, kalit: str | None, chat_id: int) -> int | None:
        r = self.db.execute("SELECT message_id FROM ketgan WHERE kalit=? AND chat_id=?", (kalit, chat_id)).fetchone()
        return r[0] if r else None

    def zaxira_chatlar(self) -> list[int]:
        """Sayt ishlamay turganda ham faqat oxirgi ma'lum ruxsatli chatlarga yuboriladi."""
        return [r[0] for r in self.db.execute("SELECT chat_id FROM ruxsat")]

    def til(self, chat_id: int) -> str | None:
        """Menejer saytda tanlagan til. Sayt o'chiq paytda ham oxirgi ma'lum qiymat ishlaydi."""
        r = self.db.execute("SELECT kod FROM til WHERE chat_id=?", (chat_id,)).fetchone()
        return r[0] if r else None

    def tilni_yozish(self, tillar: dict) -> None:
        self.db.executemany("INSERT OR REPLACE INTO til VALUES(?,?)", [(int(c), k) for c, k in tillar.items() if k])
        self.db.commit()

    async def navbatni_yuborish(self) -> None:
        # Zaxira rejimida Telegramga ketgani saytga aytilmaydi: sayt odatdagidek navbatga qo'yadi, "ketgan" jadvali esa
        # yangi xabar o'rniga o'sha xabarni tugmalari bilan yangilaydi
        for kalit, m, rasm in self.db.execute("SELECT kalit,maydonlar,rasm FROM navbat WHERE xato IS NULL ORDER BY rowid LIMIT 20").fetchall():
            maydonlar = json.loads(m)
            try:
                await self.hodisa(maydonlar, rasm, kalit)
            except SaytXatosi as e:
                if e.status not in SAYT_RADI:
                    return  # keyingi aylanishda qayta urinamiz
                # Sayt qabul qilmaydigan yozuv: o'chirmaymiz, soni va sababi holat xabarida saytga boradi
                print("Sayt hodisani rad etdi:", kalit, e.matn)
                self.db.execute("UPDATE navbat SET xato=? WHERE kalit=?", (e.matn, kalit))
            else:
                self.db.execute("DELETE FROM navbat WHERE kalit=?", (kalit,))
            self.db.commit()

    # --- Obunachilar ---
    async def bog_lash(self, kod: str, chat_id: int, ism: str) -> str:
        r = await self._so_rov("POST", "/bot/link", json={"code": kod, "chat_id": chat_id, "name": ism[:150]})
        self.db.execute("INSERT OR IGNORE INTO ruxsat VALUES(?)", (chat_id,))
        self.db.commit()
        self.tilni_yozish({chat_id: r.get("lang")})
        return r["full_name"]

    async def eski_chatlar(self, chatlar: list[int], qayta: bool = False) -> None:
        if chatlar:
            await self._so_rov("POST", "/bot/legacy-chats", json={"chat_ids": chatlar, "resubscribe": qayta})

    async def obunani_ochirish(self, chat_id: int) -> None:
        self.db.execute("DELETE FROM ruxsat WHERE chat_id=?", (chat_id,))
        self.db.commit()
        await self._so_rov("POST", "/bot/unsubscribe", json={"chat_id": chat_id})

    async def hisobot(self, chat_id: int, tur: str) -> dict:
        return await self._so_rov("GET", "/bot/report", params={"chat_id": chat_id, "kind": tur})

    async def amal(self, chat_id: int, hodisa: str, amal: str, korilgan: str) -> dict:
        return await self._so_rov("POST", "/bot/action", json={"chat_id": chat_id, "event_id": hodisa, "action": amal, "seen_status": korilgan})

    # --- Yetkazish ---
    async def yurak_urishi(self, bot: Bot) -> None:
        try:
            self.username = (await bot.get_me()).username
            self.telegram_ok, self.telegram_xato = True, None
        except Exception as e:
            self.telegram_ok, self.telegram_xato = False, telegram_sababi(e)
        rad, sabab = self.db.execute("SELECT count(*), max(xato) FROM navbat WHERE xato IS NOT NULL").fetchone()
        r = await self._so_rov("POST", "/bot/heartbeat", json={"username": self.username, "telegram_ok": self.telegram_ok, "error": self.telegram_xato, "version": VERSIYA,
                                                               "rejected": rad, "rejected_reason": sabab and sabab[:300]})
        self.db.execute("DELETE FROM ruxsat")
        self.db.executemany("INSERT OR IGNORE INTO ruxsat VALUES(?)", [(c,) for c in r["allowed_chats"]])
        self.db.commit()
        self.tilni_yozish(r.get("chat_langs") or {})

    async def xabarlarni_yetkazish(self, bot: Bot) -> int:
        items = (await self._so_rov("POST", "/bot/notifications/lease", json={"limit": 10, "media": True}))["items"]
        uzilgan = None
        for x in items:
            oldin = None if x["kind"] == "update" else self.db.execute("SELECT message_id FROM yetkazilgan WHERE id=?", (x["id"],)).fetchone()
            natija = {"ok": True, "message_id": oldin[0]} if oldin else uzilgan or await self._yubor(bot, x)
            if natija.pop("uzilgan", False):
                uzilgan = natija   # Telegram javob bermayapti: qolganlari uchun har safar kutib o'tirmaymiz
            if natija["ok"] and not oldin and x["kind"] != "update":
                # Avval mahalliy belgi: natijani saytga yetkazolmasak ham xabar ikki marta ketmaydi
                self.db.execute("INSERT OR REPLACE INTO yetkazilgan VALUES(?,?,?)", (x["id"], natija["message_id"], time.time()))
                self.db.commit()
            await self._so_rov("POST", f"/bot/notifications/{x['id']}/result", json=natija)
        for jadval in ("yetkazilgan", "ketgan"):
            self.db.execute(f"DELETE FROM {jadval} WHERE vaqt < ?", (time.time() - 30 * 86400,))
        self.db.commit()
        return len(items)

    async def _yubor(self, bot: Bot, x: dict) -> dict:
        try:
            if x["kind"] == "report":
                return {"ok": True, "message_id": (await self.hisobot_xabari(bot, x)).message_id}
            if x["kind"] == "clip":
                return {"ok": True, "message_id": (await self.klip_xabari(bot, x)).message_id}
            if x["kind"] == "report_xlsx":
                fayl = await self._so_rov("GET", f"/bot/notifications/{x['id']}/xlsx", xom=True)
                r = await bot.send_document(x["chat_id"], BufferedInputFile(fayl, x.get("file_name") or "hisobot.xlsx"), caption=matn_("excel", x.get("lang") or "uz"), reply_parameters=javob_ga(x.get("reply_to")))
                return {"ok": True, "message_id": r.message_id}
            kalit = x.get("event_key")
            # Zaxira rejimida ketgan bo'lsa yangisi yuborilmaydi, o'sha xabar to'liq matn va tugmalar bilan yangilanadi
            eski = x["message_id"] if x["kind"] == "update" else self.ketganmi(kalit, x["chat_id"])
            if eski:
                await self.xabarni_yangilash(bot, x["chat_id"], eski, x["text"], x.get("event_id"), x.get("url"), x.get("has_image"), x.get("can_act"), x.get("status"), x.get("lang") or "uz", bool(x.get("can_recheck")))
                return {"ok": True, "message_id": eski}
            m = await self.hodisa_xabari(bot, x["chat_id"], x["text"], x.get("event_id"), x.get("url"), x.get("has_image"), x.get("can_act"), x.get("status"), x.get("lang") or "uz", bool(x.get("can_recheck")))
            self.ketdi(kalit, x["chat_id"], m.message_id)
            return {"ok": True, "message_id": m.message_id}
        except TelegramRetryAfter as e:
            return {"ok": False, "error": f"Telegram cheklovi: {e.retry_after} s", "retry_after": min(int(e.retry_after) + 1, 3600)}
        except TelegramUnauthorizedError as e:
            self.telegram_ok, self.telegram_xato = False, telegram_sababi(e)
            return {"ok": False, "error": self.telegram_xato}
        except (TelegramForbiddenError, TelegramBadRequest) as e:
            return {"ok": False, "error": e.message[:300], "permanent": True}   # takrorlash natijani o'zgartirmaydi
        except (TelegramNetworkError, TelegramServerError) as e:
            return {"ok": False, "error": telegram_sababi(e), "uzilgan": True}
        except TelegramAPIError as e:
            return {"ok": False, "error": telegram_sababi(e)}
        except SaytXatosi as e:
            return {"ok": False, "error": e.matn[:300]}

    @staticmethod
    def bezak(matn: str, hodisa: str | None, url: str | None, tugma: bool, holat: str | None, til: str = "uz", solishtir: bool = False) -> tuple[str, InlineKeyboardMarkup | None]:
        """Matn va tugmalar. Tugmada ko'rinib turgan holat ham bor: eski xabar yangi qarorni bekor qila olmaydi."""
        qatorlar, k = [], HOLAT_KODI.get(holat or "new")
        t = lambda nom, kod: InlineKeyboardButton(text=matn_(nom, til), callback_data=kod)  # noqa: E731
        if hodisa and tugma and k:
            # Birinchi bosish "Ko'rildi" (tekshiruvga olinadi), ikkinchisi "Tasdiqlash": tasodifiy tegish buzilishni tasdiqlab qo'ymaydi
            qatorlar.append([t("korildi", f"s:{hodisa}:{k}") if k == "n" else t("tasdiq", f"c:{hodisa}:{k}"), t("soxta", f"f:{hodisa}:{k}")])
            qatorlar.append([t("normal", f"n:{hodisa}:{k}")])
        if hodisa and tugma and solishtir:
            q = t("1c", f"r:{hodisa}")
            qatorlar[-1].append(q) if qatorlar else qatorlar.append([q])
        if url and ochiq_manzil(url):
            tugma_url = InlineKeyboardButton(text=matn_("ochish", til), url=url)
            qatorlar.append([tugma_url])
        elif url:
            matn += f"\n\n{matn_('saytda', til)}: {url}"  # Telegram localhost manzilli tugmani qabul qilmaydi
        return matn, InlineKeyboardMarkup(inline_keyboard=qatorlar) if qatorlar else None

    async def xabarni_yangilash(self, bot: Bot, chat_id: int, message_id: int, matn: str, hodisa: str | None, url: str | None, rasm_bor: bool, tugma: bool, holat: str | None, til: str = "uz", solishtir: bool = False) -> None:
        matn, kb = self.bezak(matn, hodisa, url, tugma, holat, til, solishtir)
        for rasmli in (bool(rasm_bor), not rasm_bor):   # rasm keyin o'chirilgan yoki yuborilmagan bo'lishi mumkin
            try:
                if rasmli:
                    await bot.edit_message_caption(chat_id=chat_id, message_id=message_id, caption=matn[:1024], reply_markup=kb)
                else:
                    await bot.edit_message_text(matn[:4096], chat_id=chat_id, message_id=message_id, reply_markup=kb)
                return
            except TelegramBadRequest as e:
                if "not modified" in e.message.lower():
                    return
                if "to edit" not in e.message.lower() or "not found" in e.message.lower() or rasmli is not bool(rasm_bor):
                    raise

    async def hodisa_xabari(self, bot: Bot, chat_id: int, matn: str, hodisa: str | None, url: str | None, rasm_bor: bool, tugma: bool, holat: str | None, til: str = "uz", solishtir: bool = False) -> Message:
        matn, kb = self.bezak(matn, hodisa, url, tugma, holat, til, solishtir)
        if hodisa and rasm_bor:
            rasm = await self._so_rov("GET", f"/bot/events/{hodisa}/image", xom=True)
            try:
                return await bot.send_photo(chat_id, BufferedInputFile(rasm, "kadr.jpg"), caption=matn[:1024], reply_markup=kb)
            except TelegramBadRequest as e:
                if any(s in e.message.lower() for s in DOIMIY_XATO):
                    raise
        return await bot.send_message(chat_id, matn[:4096], reply_markup=kb)

    async def klip_xabari(self, bot: Bot, x: dict) -> Message:
        """Hodisadan oldingi 4 va keyingi 6 soniya. Ogohlantirish xabariga javob bo'lib boradi."""
        klip = await self._so_rov("GET", f"/bot/events/{x['event_id']}/video", xom=True)
        izoh, asos = matn_("klip", x.get("lang") or "uz"), javob_ga(x.get("reply_to"))
        if klip[4:8] != b"ftyp":      # serverda ffmpeg yo'q va klip WebM: Telegram uni video sifatida ko'rsatmaydi
            return await bot.send_document(x["chat_id"], BufferedInputFile(klip, "klip.webm"), caption=izoh, reply_parameters=asos)
        return await bot.send_video(x["chat_id"], BufferedInputFile(klip, "klip.mp4"), caption=izoh, reply_parameters=asos, supports_streaming=True)

    async def hisobot_xabari(self, bot: Bot, x: dict) -> Message:
        """AI hisobot: qisqa xulosa va PDF bitta xabarda (yarmi ketib, yarmi qolmaydi). PDF egasining roliga qarab saytda chiziladi."""
        matn, kb = self.bezak(x["text"], None, x.get("url"), False, None, x.get("lang") or "uz")
        if x.get("attach_pdf"):
            try:
                pdf = await self._so_rov("GET", f"/bot/notifications/{x['id']}/pdf", xom=True)
            except SaytXatosi as e:
                if e.status < 500:
                    raise            # ruxsat olingan yoki sayt javob bermadi: matn ham yuborilmaydi, keyinroq qayta uriniladi
                pdf = None           # faqat fayl chizilmadi: xulosa va havola baribir yetib boradi
            if pdf:
                return await bot.send_document(x["chat_id"], BufferedInputFile(pdf, x.get("file_name") or "hisobot.pdf"), caption=matn[:1024], reply_markup=kb)
        return await bot.send_message(x["chat_id"], matn[:4096], reply_markup=kb)

    # --- Fon vazifalari ---
    async def ishga_tushirish(self, bot: Bot, eski: list[int]) -> None:
        async def davriy(nomi: str, vazifa, oraliq: float) -> None:
            xato_vaqti = 0.0
            while True:
                try:
                    await vazifa()
                    kut = oraliq
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    kut = max(oraliq, 10)
                    if time.time() - xato_vaqti > 60:
                        print(f"[{nomi}] {type(e).__name__}: {e}")
                        xato_vaqti = time.time()
                await asyncio.sleep(kut)

        kochirildi = False

        async def beat() -> None:
            nonlocal kochirildi
            if not kochirildi:
                await self.eski_chatlar(eski)
                kochirildi = True
            await self.yurak_urishi(bot)

        await asyncio.gather(davriy("holat", beat, 30), davriy("xabarlar", lambda: self.xabarlarni_yetkazish(bot), 3), davriy("navbat", self.navbatni_yuborish, 5))

    async def yopish(self) -> None:
        if self.http:
            await self.http.close()


def telegram_sababi(e: Exception) -> str:
    if isinstance(e, TelegramUnauthorizedError):
        return "Telegram bot tokenini qabul qilmadi. Bot kompyuteridagi .env faylida BOT_TOKEN ni tekshirib, botni qayta ishga tushiring."
    if isinstance(e, TelegramNetworkError):
        return "Telegram serveriga ulanib bo'lmadi. Bot kompyuterida internetni tekshiring."
    return f"Telegram xatosi: {e}"[:300]


async def telegramni_kutish(bot: Bot) -> None:
    """Internet kechikib kelsa ham jarayon tirik qoladi: /event ochiq turadi, hodisalar saytga yozilaveradi."""
    while True:
        try:
            await bot.me()
            return
        except TelegramAPIError as e:
            print(telegram_sababi(e))
            await asyncio.sleep(10)


def javob_ga(message_id: int | None) -> ReplyParameters | None:
    return ReplyParameters(message_id=message_id, allow_sending_without_reply=True) if message_id else None


def ochiq_manzil(url: str) -> bool:
    u = urlparse(url)
    return u.scheme in ("http", "https") and "." in (u.hostname or "") and not (u.hostname or "").replace(".", "").isdigit()


def yangi_kalit() -> str:
    return "bot-" + uuid.uuid4().hex


def buyruqlar(sayt: Sayt) -> Router:
    """Prototipdagi /hisobot, /tekshiruvdagilar, /oxirgi_video va xabar tugmalari."""
    r = Router()

    async def javob(m: Message, tur: str) -> None:
        try:
            d = await sayt.hisobot(m.chat.id, tur)
        except SaytXatosi as e:
            await m.answer(e.matn)
            return
        if d.get("event_id"):
            await sayt.hodisa_xabari(m.bot, m.chat.id, d["text"], d["event_id"], d["url"], d["has_image"], d["can_act"], d["status"], d.get("lang") or "uz", bool(d.get("can_recheck")))
        else:
            await m.answer(d["text"])

    @r.message(Command("hisobot"))
    async def _hisobot(m: Message) -> None:
        await javob(m, "today")

    @r.message(Command("tekshiruvdagilar"))
    async def _ochiq(m: Message) -> None:
        await javob(m, "pending")

    @r.message(Command("oxirgi_video", "oxirgi"))
    async def _oxirgi(m: Message) -> None:
        await javob(m, "latest")

    @r.callback_query(F.data.regexp(r"^[nirscf]:[0-9a-f-]{36}(:[nu])?$"))
    async def _tugma(q: CallbackQuery) -> None:
        amal, hodisa = {"n": "normal", "i": "investigate", "r": "recheck", "s": "seen", "c": "confirm", "f": "false_alarm"}[q.data[0]], q.data[2:38]
        korilgan = "under_review" if q.data.endswith(":u") else "new"   # 1.0 versiya yuborgan tugmalarda holat yo'q
        try:
            d = await sayt.amal(q.message.chat.id, hodisa, amal, korilgan)
            await q.answer(d["message"][:190], show_alert=amal == "recheck")
        except SaytXatosi as e:
            await q.answer(e.matn[:190], show_alert=True)
            if "text" not in e.qoshimcha:
                return
            d = e.qoshimcha          # holat o'zgargan: shu xabarning o'zi ham yangilanadi
        url = d.get("url") or next((b.url for qator in (q.message.reply_markup.inline_keyboard if q.message.reply_markup else []) for b in qator if b.url), None)
        try:
            await sayt.xabarni_yangilash(q.bot, q.message.chat.id, q.message.message_id, d["text"], hodisa, url, bool(q.message.photo), True, d["status"], sayt.til(q.message.chat.id) or "uz", bool(d.get("can_recheck")))
        except TelegramAPIError as e:
            print("Xabar yangilanmadi:", e)

    return r

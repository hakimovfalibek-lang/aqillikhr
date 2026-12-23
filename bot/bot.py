"""Aqillik HR: Telegram bot + voqealarni qabul qiluvchi server (admin panelsiz)."""
import asyncio, os, sqlite3, hmac
from collections import deque
from datetime import datetime, timezone, timedelta

from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.exceptions import TelegramBadRequest, TelegramEntityTooLarge
from aiogram.filters import Command, CommandObject
from aiogram.types import Message, BufferedInputFile
from dotenv import load_dotenv

from integratsiya import SAYT_RADI, Sayt, SaytXatosi, buyruqlar, telegramni_kutish, yangi_kalit
from tillar import m as matn_, tanla

load_dotenv()
TOKEN = os.environ["BOT_TOKEN"]
KOD = os.environ["KIRISH_KODI"]      # rahbar /start KOD deb yozadi
API_KEY = os.environ["API_KEY"]      # kamera dasturi shu kalit bilan ulanadi
TZ = timezone(timedelta(hours=5))    # Toshkent vaqti

db = sqlite3.connect("aqillik.db")
db.execute("CREATE TABLE IF NOT EXISTS rahbar(chat_id INTEGER PRIMARY KEY)")
db.execute("CREATE TABLE IF NOT EXISTS voqea(vaqt TEXT, kamera TEXT, matn TEXT)")
db.commit()
dp = Dispatcher()
korilgan = deque(maxlen=500)         # qayta yuborilgan so'rov Telegramga ikkinchi marta ketmasin
sayt = Sayt.muhitdan(db)             # None — sayt ulanmagan, bot avvalgidek mustaqil ishlaydi
if sayt:
    dp.include_router(buyruqlar(sayt))

def til(m: Message) -> str:
    """Saytdagi hisob tili, bo'lmasa Telegram ilovasining tili."""
    return (sayt.til(m.chat.id) if sayt else None) or tanla(m.from_user.language_code if m.from_user else None)

def rahbarlar():
    return [r[0] for r in db.execute("SELECT chat_id FROM rahbar")]

@dp.message(Command("start"))
async def start(m: Message, command: CommandObject):
    if not hmac.compare_digest((command.args or "").encode(), KOD.encode()):
        if sayt and command.args:        # saytda olingan bir martalik shaxsiy kod
            try:
                ism = await sayt.bog_lash(command.args, m.chat.id, m.from_user.full_name if m.from_user else "")
                return await m.answer(matn_("ulandi_sayt", til(m), ism))
            except SaytXatosi as e:
                return await m.answer(e.matn)
        return await m.answer(matn_("kirish", til(m)))
    db.execute("INSERT OR IGNORE INTO rahbar VALUES(?)", (m.chat.id,))
    db.commit()
    if sayt:
        try:
            await sayt.eski_chatlar([m.chat.id], qayta=True)
        except SaytXatosi as e:
            print("Saytga yozilmadi:", e)
    await m.answer(matn_("ulandi", til(m)))

@dp.message(Command("stop"))
async def stop(m: Message):
    db.execute("DELETE FROM rahbar WHERE chat_id=?", (m.chat.id,))
    db.commit()
    if sayt:
        try:
            await sayt.obunani_ochirish(m.chat.id)
        except SaytXatosi:
            return await m.answer(matn_("stop_xato", til(m)))
    await m.answer(matn_("ochirildi", til(m)))

@dp.message(Command("bugun"))
async def bugun(m: Message):
    if sayt:
        try:
            return await m.answer((await sayt.hisobot(m.chat.id, "today"))["text"])
        except SaytXatosi as e:
            if e.status:                 # ruxsat yo'q va h.k.; sayt o'chiq bo'lsa mahalliy bazadan
                return await m.answer(e.matn)
    if m.chat.id not in rahbarlar():
        return
    sana = datetime.now(TZ).strftime("%Y-%m-%d")
    rows = db.execute("SELECT vaqt,kamera,matn FROM voqea WHERE vaqt LIKE ? ORDER BY vaqt",
                      (sana + "%",)).fetchall()
    if not rows:
        return await m.answer(matn_("voqea_yoq", til(m)))
    oxirgi = "\n".join(f"{v[11:]} | {k} | {t[:80]}" for v, k, t in rows[-20:])
    await m.answer(matn_("bugun", til(m), sana, len(rows), oxirgi))

async def voqea(request: web.Request):
    if not hmac.compare_digest(request.headers.get("X-API-Key", "").encode(), API_KEY.encode()):
        return web.json_response({"xato": "ruxsat yo'q"}, status=401)
    data = await request.post()
    kamera = str(data.get("kamera", "Noma'lum"))[:50]
    matn = str(data.get("matn", "Voqea"))[:500]
    rasm = data["rasm"].file.read() if "rasm" in data else None
    kalit = request.headers.get("Idempotency-Key") or yangi_kalit()
    if kalit in korilgan:
        return web.json_response({"yuborildi": 0, "dublikat": True})
    vaqt = datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S")
    db.execute("INSERT INTO voqea VALUES(?,?,?)", (vaqt, kamera, matn))
    db.commit()

    # Sayt ulangan bo'lsa: yozuv va xabarlarni backend boshqaradi (yagona haqiqat manbai)
    if sayt:
        maydonlar = {k: v for k, v in data.items() if isinstance(v, str) and k != "qurilma_vaqti"} | {"kamera": kamera, "matn": matn}
        maydonlar.setdefault("vaqt", datetime.now(TZ).isoformat())
        try:
            javob = await sayt.hodisa(maydonlar, rasm, kalit)
            return web.json_response({"yuborildi": javob["navbatga"], "hodisa_id": javob["id"], "dublikat": javob["dublikat"]})
        except SaytXatosi as e:
            rad = e.matn if e.status in SAYT_RADI else None
            print("Sayt hodisani olmadi, zaxira rejim:", e.status, e.matn)

    korilgan.append(kalit)
    bot, yuborildi = request.app["bot"], 0
    for chat_id in (sayt.zaxira_chatlar() if sayt else rahbarlar()):
        if sayt and sayt.ketganmi(kalit, chat_id):
            continue                     # sayt yozib ulgurgan va xabar navbat orqali ketgan
        chat_tili = (sayt.til(chat_id) if sayt else None) or "uz"
        xabar = matn_("voqea", chat_tili, matn, kamera, vaqt)
        try:
            try:
                r = await bot.send_photo(chat_id, BufferedInputFile(rasm, "kadr.jpg"), caption=xabar) if rasm else await bot.send_message(chat_id, xabar)
            except (TelegramBadRequest, TelegramEntityTooLarge):
                if not rasm:
                    raise
                r = await bot.send_message(chat_id, xabar + "\n" + matn_("rasmsiz", chat_tili))   # buzuq yoki juda katta rasm
            if sayt:
                sayt.ketdi(kalit, chat_id, r.message_id)
            yuborildi += 1
        except Exception as e:
            print("Yuborilmadi:", chat_id, e)
    if sayt:
        sayt.navbatga(maydonlar, rasm, kalit, rad)
        return web.json_response({"yuborildi": yuborildi, "navbatda": True}, status=202)
    return web.json_response({"yuborildi": yuborildi})

async def main():
    # TELEGRAM_API_BASE — faqat test yoki mahalliy Bot API serveri uchun
    baza = os.getenv("TELEGRAM_API_BASE")
    bot = Bot(TOKEN, session=AiohttpSession(api=TelegramAPIServer.from_base(baza)) if baza else None)
    app = web.Application(client_max_size=30 * 1024 * 1024)
    app["bot"] = bot
    app.router.add_post("/event", voqea)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", int(os.getenv("BOT_PORT", "8080"))).start()
    fon = asyncio.create_task(sayt.ishga_tushirish(bot, rahbarlar())) if sayt else None
    try:
        await telegramni_kutish(bot)
        await dp.start_polling(bot)
    finally:
        if fon:
            fon.cancel()
            await sayt.yopish()

if __name__ == "__main__":
    asyncio.run(main())

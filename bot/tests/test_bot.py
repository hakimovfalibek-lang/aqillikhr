"""bot.py haqiqiy jarayon + haqiqiy backend + PostgreSQL; faqat Telegram serveri soxta.

BACKEND_PYTHON=<backend venv>/bin/python TEST_DATABASE_URL=...aqillik_test_bot pytest bot/tests
"""
import asyncio
import json
import re
import threading
import time
from datetime import datetime, timedelta, timezone

import pytest
import requests
from aiohttp import ClientSession, web
from muhit import BOT, JPG, Muhit, kut, port  # noqa: F401


def tugma_kodi(x, nom):
    """Xabarda hozir ko'rinib turgan tugmaning callback_data qiymati; tugma bo'lmasa None."""
    return next((b["callback_data"] for q in json.loads(x["tugmalar"] or '{"inline_keyboard":[]}')["inline_keyboard"] for b in q if nom in b["text"] and "callback_data" in b), None)


@pytest.fixture
def m(tmp_path):
    x = Muhit(tmp_path)
    yield x
    x.yop()


@pytest.fixture
def yolgiz(tmp_path):
    x = Muhit(tmp_path, sayt=False)
    yield x
    x.yop()


def test_saytsiz_avvalgidek_ishlaydi(yolgiz):
    """Regressiya: AQILLIK_API_URL yo'q — eski xatti-harakat to'liq saqlangan."""
    m = yolgiz
    m.bot_on()
    m.tg.yoz(7, "/start xato")
    kut(lambda: any("Kirish uchun" in x["matn"] for x in m.tg.xabarlar))
    m.tg.yoz(7, "/start eski-kod")
    kut(lambda: any("Voqealar shu yerga keladi" in x["matn"] for x in m.tg.xabarlar))
    assert m.kamera().json() == {"yuborildi": 1}
    x = m.tg.xabarlar[-1]
    assert x["rasm"] == JPG and x["matn"].startswith("Voqea: Odam paydo bo'ldi (1 kishi)\nKamera: Ombor A\nVaqt:")
    m.tg.yoz(7, "/bugun")
    kut(lambda: any("jami 1 ta voqea" in x["matn"] for x in m.tg.xabarlar))
    assert m.kamera(kalit="k1").json()["yuborildi"] == 1 and m.kamera(kalit="k1").json()["dublikat"]
    m.tg.yoz(7, "/stop")
    kut(lambda: any("o'chirildi" in x["matn"] for x in m.tg.xabarlar))
    assert m.kamera().json() == {"yuborildi": 0}


def test_toliq_yol_tugmalar_va_qayta_urinish(m):
    m.bot_on()
    m.ulash(42)
    r = m.kamera().json()
    assert r["yuborildi"] == 1 and r["hodisa_id"]
    x = kut(lambda: m.tg.xabarlar and m.tg.xabarlar[0], izoh="xabar")
    assert x["chat_id"] == 42 and x["rasm"] == JPG and "Ish vaqtidan tashqari harakat" in x["matn"]
    assert "hr.example.uz/hodisalar/" + r["hodisa_id"] in x["tugmalar"] and "Normal jarayon" in x["tugmalar"]
    holat = lambda: m.api("GET", "/integrations/telegram/notifications")  # noqa: E731
    kut(lambda: holat()[0]["status"] == "delivered")
    ov = m.api("GET", "/integrations")["telegram"]
    assert ov["state"] == "connected" and ov["username"] == "aqillik_sinov_bot"
    # Tugmalar
    m.tg.tugma(42, x["id"], tugma_kodi(x, "Ko'rildi"))
    kut(lambda: m.api("GET", f"/events/{r['hodisa_id']}")["status"] == "under_review", izoh="tekshiruv")
    kut(lambda: "Holat: Tekshiruvda" in x["matn"] and not tugma_kodi(x, "Ko'rildi"), izoh="xabar yangilandi")
    m.tg.tugma(42, x["id"], tugma_kodi(x, "Normal jarayon"))
    e = kut(lambda: (e := m.api("GET", f"/events/{r['hodisa_id']}"))["status"] == "resolved" and e, izoh="normal")
    assert e["history"][-1]["channel"] == "telegram" and e["history"][-1]["user"] == "Ega Sinov"
    # Begona chat tugmasi
    r2 = m.kamera(vaqt="2026-12-20T23:00:00+05:00", matn="Odam paydo bo'ldi (2 kishi)").json()["hodisa_id"]
    m.tg.tugma(999, 1, f"n:{r2}")
    kut(lambda: any(c[0] == "answerCallbackQuery" and "ruxsati yo" in c[1].get("text", "") for c in m.tg.chaqiruvlar), izoh="begona")
    assert m.api("GET", f"/events/{r2}")["status"] == "new"
    # 429 → qayta urinish → bitta xabar
    kut(lambda: len(m.tg.xabarlar) == 2)
    m.tg.xatolar.append((429, {"error_code": 429, "description": "Too Many Requests: retry after 1", "parameters": {"retry_after": 1}}))
    m.kamera(matn="Odam paydo bo'ldi (3 kishi)")
    kut(lambda: len(m.tg.xabarlar) == 3, 30, "429 dan keyin yetkazish")
    n = kut(lambda: (n := holat()[0])["status"] == "delivered" and n)
    assert n["attempts"] == 2
    # Foydalanuvchi botni bloklagan → qayta urinilmaydi, xato saytda ko'rinadi
    m.tg.xatolar.append((403, {"error_code": 403, "description": "Forbidden: bot was blocked by the user"}))
    m.kamera(matn="Odam paydo bo'ldi (4 kishi)")
    n = kut(lambda: (n := holat()[0])["status"] == "failed" and n)
    assert n["attempts"] == 1 and "blocked" in n["last_error"]
    m.tg.yoz(42, "/tekshiruvdagilar")
    kut(lambda: any(re.search(r"Ochiq hodisalar: \d", y["matn"]) for y in m.tg.xabarlar), izoh="buyruq")


def test_sayt_ochsa_zaxira_va_keyin_sinxron(m):
    m.bot_on()
    m.ulash(42)
    m.sayt_off()
    r = m.kamera(kalit="uzilish-1")
    assert r.status_code == 202 and r.json() == {"yuborildi": 1, "navbatda": True}   # Telegramga baribir yetdi
    assert m.tg.xabarlar[-1]["matn"].startswith("Voqea:")
    assert m.kamera(kalit="uzilish-1").json()["dublikat"]
    m.bot_off()          # bot ham qayta ishga tushsin: navbat diskda saqlanadi
    m.sayt_on()
    m.bot_on()
    it = kut(lambda: m.api("GET", "/events")["items"], 25, "sinxron")
    e = m.api("GET", f"/events/{it[0]['id']}")
    assert len(it) == 1 and [h["action"] for h in e["history"]] == ["received"]
    # Ikkinchi xabar yuborilmaydi: zaxira xabarning o'zi to'liq matn va tugmalar oladi
    x = kut(lambda: tugma_kodi(m.tg.xabarlar[0], "Normal jarayon") and m.tg.xabarlar[0], 15, "zaxira xabar yangilandi")
    assert "Holat: Yangi" in x["matn"] and len(m.tg.xabarlar) == 1
    kut(lambda: m.api("GET", f"/events/{it[0]['id']}")["notifications"][0]["status"] == "delivered", izoh="yetkazildi deb belgilandi")


def test_eski_rahbar_kochadi(m):
    m.env, sayt_env = {k: v for k, v in m.env.items() if not k.startswith("AQILLIK")}, m.env
    m.bot_on()
    m.tg.yoz(77, "/start eski-kod")
    kut(lambda: any(x["chat_id"] == 77 for x in m.tg.xabarlar))
    m.bot_off()
    m.env = sayt_env
    m.tg.yangiliklar.clear()
    m.tg.xabarlar.clear()
    m.bot_on()
    kut(lambda: m.api("GET", "/integrations")["telegram"]["recipients"], izoh="ko'chirish")
    m.kamera()
    x = kut(lambda: m.tg.xabarlar and m.tg.xabarlar[0])
    assert x["chat_id"] == 77 and "Normal jarayon" not in (x["tugmalar"] or "")   # kimligi noma'lum chatga tugma berilmaydi


def test_telegram_ishlamasa_bot_toxtamaydi(m):
    """Internet kompyuterdan kechroq kelsa yoki token noto'g'ri bo'lsa: bot tirik, hodisa saqlanadi, saytda tushunarli sabab chiqadi."""
    def sabab():
        return m.api("GET", "/integrations")["telegram"]["last_error"] or ""

    m.tg.nosoz = "aloqa"
    m.bot_on()
    kut(lambda: "internet" in sabab(), 20, "aloqa sababi")
    time.sleep(3)
    assert m.jarayon.poll() is None and m.kamera().status_code == 200
    assert len(m.api("GET", "/events")["items"]) == 1
    m.bot_off()
    m.tg.nosoz = "token"
    m.bot_on()
    kut(lambda: "BOT_TOKEN" in sabab(), 20, "token sababi")
    time.sleep(3)
    assert m.jarayon.poll() is None and m.kamera().status_code == 200
    m.tg.nosoz = None        # Telegram qaytdi: qayta ishga tushirmasdan ishlab ketadi
    m.ulash(42)


def test_eski_tugma_qarorni_bekor_qilmaydi(m):
    """Auditdagi CRITICAL-1: saytda tasdiqlangan hodisa eski Telegram xabaridagi tugma bilan yopilib ketardi."""
    m.bot_on()
    m.ulash(42)
    hid = m.kamera().json()["hodisa_id"]
    x = kut(lambda: m.tg.xabarlar and m.tg.xabarlar[0])
    eski = {n: tugma_kodi(x, n) for n in ("Normal jarayon", "Ko'rildi")}
    kut(lambda: m.api("GET", f"/events/{hid}")["notifications"][0]["status"] == "delivered")
    m.api("POST", f"/events/{hid}/status", status="confirmed", confirmed_kind="inventory_discrepancy", note="12 quti kam", version=1)
    for kod in (*eski.values(), f"n:{hid}"):          # oxirgisi: 1.0 versiya yuborgan tugma
        m.tg.chaqiruvlar.clear()
        m.tg.tugma(42, x["id"], kod)
        j = kut(lambda: next((c[1]["text"] for c in m.tg.chaqiruvlar if c[0] == "answerCallbackQuery"), None), izoh="javob")
        assert "Tasdiqlangan" in j and "saytda" in j
    e = m.api("GET", f"/events/{hid}")
    assert e["status"] == "confirmed" and e["confirmed_kind"] == "inventory_discrepancy"
    kut(lambda: "Holat: Tasdiqlangan" in x["matn"], izoh="xabar yangilandi")
    assert not tugma_kodi(x, "Normal jarayon") and hid in x["tugmalar"] and len(m.tg.xabarlar) == 1
    # Tugma bosilmasa ham, saytdagi o'zgarish xabarga o'zi yetib boradi
    m.api("POST", f"/events/{hid}/status", status="resolved", version=e["version"])
    kut(lambda: "Holat: Yopilgan" in x["matn"], izoh="sayt qarori xabarda")


def test_soati_notogri_va_katta_kadr_yoqolmaydi(m):
    """Auditdagi CRITICAL-2: hodisa saytda ham, Telegramda ham yo'q edi."""
    m.bot_on()
    m.ulash(42)
    vaqt = datetime.now(timezone.utc) + timedelta(minutes=10)
    assert m.kamera(vaqt=vaqt.isoformat()).status_code == 200
    r = requests.post(f"http://127.0.0.1:{m.ep}/event", headers={"X-API-Key": "kamera-kaliti"}, data={"kamera": "Ombor A", "matn": "Odam paydo bo'ldi (2 kishi)"},
                      files={"rasm": ("k.jpg", JPG + b"\0" * 6_000_000, "image/jpeg")}, timeout=30)
    assert r.status_code == 200
    kut(lambda: len(m.tg.xabarlar) == 2, izoh="ikkala xabar")
    it = {e["description"]: m.api("GET", f"/events/{e['id']}") for e in m.api("GET", "/events")["items"]}
    assert any(h["rule"] == "clock_unknown" for h in it["Odam paydo bo'ldi (1 kishi)"]["rule_hits"])
    assert any(h["action"] == "evidence_rejected" for h in it["Odam paydo bo'ldi (2 kishi)"]["history"])


def test_sayt_sekin_bolsa_xabar_bitta(m):
    """Sayt hodisani yozdi, lekin javobi botning kutish vaqtidan kechikdi: bot zaxira rejimga o'tadi, xabar takrorlanmaydi."""
    pp, sekin = port(), [1]

    async def orada(req):
        tana = await req.read()
        h = {k: v for k, v in req.headers.items() if k.lower() not in ("host", "content-length", "transfer-encoding")}
        async with ClientSession() as c, c.request(req.method, f"http://127.0.0.1:{m.bp}{req.path_qs}", data=tana, headers=h) as r:
            out = await r.read()
            if req.path.endswith("/ingest/events") and sekin:
                sekin.pop()
                await asyncio.sleep(23)
            return web.Response(body=out, status=r.status, content_type=r.content_type)

    def xizmat():
        lp = asyncio.new_event_loop()
        asyncio.set_event_loop(lp)
        app = web.Application(client_max_size=10**8)
        app.router.add_route("*", "/{yol:.*}", orada)
        run = web.AppRunner(app)
        lp.run_until_complete(run.setup())
        lp.run_until_complete(web.TCPSite(run, "127.0.0.1", pp).start())
        lp.run_forever()

    threading.Thread(target=xizmat, daemon=True).start()
    m.env["AQILLIK_API_URL"] = f"http://127.0.0.1:{pp}"
    m.bot_on()
    m.ulash(42)
    assert m.kamera(kalit="sekin").status_code == 202
    kut(lambda: m.api("GET", "/integrations")["telegram"]["queue"].get("delivered") == 1, 20, "yetkazildi")
    time.sleep(6)
    assert len(m.api("GET", "/events")["items"]) == 1 and len(m.tg.xabarlar) == 1 and tugma_kodi(m.tg.xabarlar[0], "Normal jarayon")


def test_telegram_serveri_xatosi_navbatni_buzmaydi(m):
    """5xx xatosi bot navbatini yiqitardi va xabar sababsiz "yetkazilmadi" bo'lib qolardi."""
    m.bot_on()
    m.ulash(42)
    m.tg.xatolar.append((502, {"error_code": 502, "description": "Bad Gateway"}))
    m.kamera()
    n = kut(lambda: (n := m.api("GET", "/integrations/telegram/notifications")[0])["attempts"] == 1 and n["last_error"] and n, izoh="xato yozildi")
    assert n["status"] == "queued" and "Bad Gateway" in n["last_error"]
    kut(lambda: len(m.tg.xabarlar) == 1, 25, "tiklangach yetdi")


def hisobotlar(m):
    return [x for x in m.tg.xabarlar if "hisobot" in x["matn"].lower() and "/ai-hisobotlar/" in (x["tugmalar"] or "")]


def test_ai_hisobot_pdf_bilan_bir_marta_yetadi(m):
    """Hisobot so'ralmasdan navbatga tushadi, bot uni PDF ilova bilan bitta xabarda yuboradi. Telegram 429 bersa, bot yoki sayt o'chib yonsa ham takror ketmaydi."""
    m.bot_on()
    m.ulash(42)
    m.kamera()
    kut(lambda: len(m.tg.xabarlar) == 1, izoh="hodisa xabari")
    m.tg.xatolar.append((429, {"error_code": 429, "description": "Too Many Requests: retry after 1", "parameters": {"retry_after": 1}}))
    r = m.api("POST", "/reports", kind="daily", notify=True)
    x = kut(lambda: hisobotlar(m), 30, "hisobot")[0]
    assert x["fayl"][0] == f"aqillik-hr-{r['code']}.pdf" and x["fayl"][1][:5] == b"%PDF-" and x["chat_id"] == 42
    assert "Kunlik hisobot" in x["matn"] and "Hodisalar: 1" in x["matn"] and len(x["matn"]) <= 1024
    kanal = lambda: {d["channel"]: d["status"] for d in m.api("GET", f"/reports/{r['id']}")["deliveries"]}  # noqa: E731
    kut(lambda: kanal()["telegram"] == "delivered", izoh="yetkazildi")
    assert kanal() == {"website": "published", "pdf": "generated", "xlsx": "generated", "telegram": "delivered"}
    # Kritik hodisaning hisoboti alohida xabar yubormagan: hodisaning o'z xabari yetarli
    k = m.api("GET", "/reports?kind=critical")["items"][0]
    assert k["channels"]["telegram"] == {"delivered": 1} and len(m.tg.xabarlar) == 2
    # Bot o'chiq paytda tuzilgan hisobot kutib turadi va bir marta yetadi
    m.bot_off()
    r2 = m.api("POST", "/reports", kind="weekly", notify=True)
    kut(lambda: m.api("GET", f"/reports/{r2['id']}")["status"] == "validated", izoh="tuzildi")
    m.sayt_off()
    m.sayt_on()                      # navbat bazada: server qayta yonsa ham joyida
    assert {d["status"] for d in m.api("GET", f"/reports/{r2['id']}")["deliveries"] if d["channel"] == "telegram"} == {"queued"}
    m.bot_on()
    kut(lambda: len(hisobotlar(m)) == 1 and any("Haftalik" in x["matn"] for x in m.tg.xabarlar), 30, "ikkinchi hisobot")
    time.sleep(4)
    assert len(m.tg.xabarlar) == 3 and sum("Haftalik" in x["matn"] for x in m.tg.xabarlar) == 1


def test_real_vaqt_ogohlantirish_tugma_klip_va_pauza(tmp_path):
    """Kamera → bot → sayt → Telegram: rasm, aniq matn (menejer tilida), uchta tugma, klip javob bo'lib keladi, bir daqiqadagi takror yangi xabar bo'lmaydi."""
    m = Muhit(tmp_path, pauza=60)
    try:
        m.bot_on()
        m.ulash(42)
        m.api("PUT", "/auth/preferences", language="ru")
        t0 = time.time()
        hid = m.kamera().json()["hodisa_id"]
        x = kut(lambda: m.tg.xabarlar and m.tg.xabarlar[0], izoh="ogohlantirish")
        assert time.time() - t0 < 6 and x["usul"] == "sendPhoto" and x["rasm"] == JPG
        for q in ("Движение вне рабочего времени", "Камера: Ombor A", "Уровень риска: 🔴 Высокий", "Время: ", "Состояние: Новое"):
            assert q in x["matn"], q
        assert tugma_kodi(x, "Просмотрено") and tugma_kodi(x, "Ложный сигнал") and "Открыть на сайте" in str(json.loads(x["tugmalar"])) and hid in x["tugmalar"]
        assert "1С" not in str(json.loads(x["tugmalar"]))                      # odam signali hujjat bilan solishtirilmaydi
        kut(lambda: m.api("GET", f"/events/{hid}")["notifications"][0]["status"] == "delivered", izoh="yetkazildi")
        # Klip 6-10 soniyadan keyin tayyor bo'ladi: o'sha xabarga javob bo'lib boradi
        klip = bytes.fromhex("0000001866747970") + b"mp42" + b"\0" * 500
        r = requests.post(f"http://127.0.0.1:{m.bp}/api/v1/ingest/events/{hid}/video", headers={"X-API-Key": m.env["AQILLIK_INGEST_KEY"]}, files={"video": ("k.mp4", klip, "video/mp4")}, timeout=10)
        assert r.status_code < 300, r.text
        v = kut(lambda: next((y for y in m.tg.xabarlar if y["usul"] == "sendVideo"), None), izoh="klip")
        assert v["fayl"] == ("klip.mp4", klip) and v["javob"] == x["id"] and v["matn"] == "🎬 Видео события"
        # Pauza: hodisalar yoziladi, xabar bitta qoladi va unda takror soni ko'rinadi
        for i in range(3):
            assert m.kamera(kalit=f"takror-{i}").json()["yuborildi"] == 0
        kut(lambda: "Повторов: +3" in x["matn"], izoh="takror soni")
        assert len(m.api("GET", "/events")["items"]) == 4 and len(m.tg.xabarlar) == 2
        # Ko'rildi → Tasdiqlash: ikki alohida bosish
        m.tg.tugma(42, x["id"], tugma_kodi(x, "Просмотрено"))
        kut(lambda: m.api("GET", f"/events/{hid}")["status"] == "under_review", izoh="ko'rildi")
        kod = kut(lambda: tugma_kodi(x, "Подтвердить"), izoh="tugma almashdi")
        m.tg.tugma(42, x["id"], kod)
        e = kut(lambda: (e := m.api("GET", f"/events/{hid}"))["status"] == "confirmed" and e, izoh="tasdiq")
        assert e["confirmed_kind"] == "security_breach" and e["history"][-1]["channel"] == "telegram"
        kut(lambda: "Состояние: Подтверждено" in x["matn"] and not tugma_kodi(x, "Ложный сигнал"), izoh="yakuniy holat")
        # Soxta signal boshqa hodisada
        h2 = m.kamera(vaqt="2026-12-20T23:00:00+05:00").json()["hodisa_id"]
        y = kut(lambda: next((z for z in m.tg.xabarlar if h2 in (z["tugmalar"] or "")), None), izoh="ikkinchi ogohlantirish")
        m.tg.tugma(42, y["id"], tugma_kodi(y, "Ложный сигнал"))
        e = kut(lambda: (e := m.api("GET", f"/events/{h2}"))["status"] == "false_positive" and e, izoh="soxta")
        assert "soxta signal" in e["history"][-1]["note"] or "ложный сигнал" in e["history"][-1]["note"]
    finally:
        m.yop()


def test_ai_hisobot_excel_bilan_va_obunani_ochirish(m):
    """Jadvalda Excel yoqilgan bo'lsa: 1-xabar xulosa + PDF, 2-xabar Excel (javob bo'lib). Obunani o'chirgan odamga kelmaydi, test tugmasi ishlaydi."""
    m.bot_on()
    m.ulash(42)
    m.api("PUT", "/reports/schedules", kind="daily", enabled=True, hour=20, minute=0, weekday=1, month_day=1, telegram=True, attach_pdf=True, attach_xlsx=True)
    r = m.api("POST", "/reports", kind="daily", notify=True)
    x = kut(lambda: hisobotlar(m), 30, "hisobot")[0]
    e = kut(lambda: next((y for y in m.tg.xabarlar if y["fayl"] and y["fayl"][0].endswith(".xlsx")), None), 30, "excel")
    assert x["fayl"][1][:5] == b"%PDF-" and e["fayl"][0] == f"aqillik-hr-{r['code']}.xlsx" and e["fayl"][1][:2] == b"PK" and e["javob"] == x["id"]
    q = m.api("GET", "/integrations")["telegram"]["recipients"][0]
    m.api("PATCH", f"/integrations/telegram/recipients/{q['id']}", reports=False)
    r2 = m.api("POST", "/reports", kind="weekly", notify=True)
    kut(lambda: m.api("GET", f"/reports/{r2['id']}")["status"] == "validated", izoh="tuzildi")
    m.api("POST", "/integrations/telegram/test", recipient_id=q["id"])
    kut(lambda: any("test xabari" in y["matn"] for y in m.tg.xabarlar), izoh="test xabari")
    time.sleep(3)
    assert not any("Haftalik" in y["matn"] for y in m.tg.xabarlar) and len(m.tg.xabarlar) == 3

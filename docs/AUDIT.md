# Aqillik HR — boshlang‘ich texnik audit

**Sana:** 2026-12-22 · **Ko‘rilgan manbalar:** `Aqillik HR — B2B SaaS MVP.jsx` (2009+ qator), `Pitch Deck.pdf` (10 sahifa), `aqillik-bot.zip` (`bot.py`, `kamera.py`, `requirements.txt`, `.env.example`).
Repozitoriy, `package.json`, lockfile, backend API va biznes bazasi **mavjud emas edi**.

## 1. Funksiyalar tasnifi (ish boshlanishidan oldin)

| Funksiya | Joyi | Holati | Dalil |
|---|---|---|---|
| Kamera kadrida odamni aniqlash | `kamera.py` | ✅ Ishlaydi | YOLOv8n, `classes=[0]`, 5 kadr ketma-ket filtri |
| Kamera uzilsa qayta ulanish | `kamera.py` | ✅ Ishlaydi | `cap.release()` → 3 s → qayta ochish |
| Hodisani botga yuborish | `kamera.py → bot.py /event` | ✅ Ishlaydi | multipart: `kamera`, `matn`, `rasm`; `X-API-Key` |
| Telegramga rasm + matn yuborish | `bot.py` | ✅ Ishlaydi | `send_photo` / `send_message` |
| Rahbarni KOD bilan ulash, `/bugun`, `/stop` | `bot.py` | ✅ Ishlaydi | SQLite `rahbar`, `voqea` |
| Hodisalar arxivi | `bot.py` | 🟡 Qisman | Matn saqlanadi, **rasm saqlanmaydi**, ID va status yo‘q |
| Yetkazishni qayta urinish | `bot.py` | ❌ Yo‘q | Xato faqat `print` qilinadi — xabar yo‘qoladi |
| Webcam oldindan ko‘rish | JSX | 🟡 Qisman | `getUserMedia` ishlaydi, lekin kadr hech qayerda tahlil qilinmaydi |
| Real Telegram test xabari | JSX | 🟡 Qisman, **xavfli** | Bot token brauzerdan to‘g‘ridan-to‘g‘ri yuboriladi |
| Ish haqi formulasi | JSX | 🟡 Qisman | `soat×stavka + qo‘shimcha×stavka×1.5 + bonus` to‘g‘ri, lekin soatlar qo‘lda kiritiladi, `float` arifmetika |
| CSV eksport | JSX | 🟡 Qisman | CSV ishlaydi; haqiqiy XLSX va PDF yo‘q |
| “LIVE · 25 FPS”, “3/3 onlayn” | JSX | 🎭 Simulyatsiya | Qattiq yozilgan matn |
| Video arxiv va “video” | JSX | 🎭 Simulyatsiya | SVG animatsiya |
| Face ID, liveness % | JSX | 🎭 Simulyatsiya | `11 + Math.random() * 12` |
| AI ishonchi (97.2% …) | JSX | 🎭 Simulyatsiya | Doimiy sonlar |
| 1C hujjatlar / “1C:Enterprise” | JSX | 🎭 Simulyatsiya | `useState` massivi |
| 1C moslik tekshiruvi | JSX | 🎭 + **mantiqan xato** | Faqat ism va son mos kelsa hodisani avtomatik yopadi |
| O‘ngdagi Telegram paneli | JSX | 🎭 Simulyatsiya | Haqiqiy botga aloqasi yo‘q |
| Login, rollar, tashkilotlar | — | ❌ Yo‘q | — |
| Doimiy saqlash | JSX | ❌ Yo‘q | Sahifa yangilansa hammasi yo‘qoladi |
| Audit jurnali, testlar, migratsiya | — | ❌ Yo‘q | — |
| Real 1C ulanishi | — | 🔌 Tashqi ma’lumot kerak | 1C nashri (OData/HTTP-servis), manzil, login, konfiguratsiya nomi noma’lum |
| Real Telegram yetkazish | `bot.py` | 🔌 Token kerak | `BOT_TOKEN` foydalanuvchida |

## 2. Topilgan muammolar

**Xavfsizlik**
1. *(Yuqori)* JSX bot tokenini brauzerda so‘raydi va `api.telegram.org`ga yuboradi — token har bir foydalanuvchiga ochiq.
2. *(Yuqori)* Hech qanday autentifikatsiya va tenant ajratish yo‘q.
3. *(O‘rta)* `bot.py`: `rasm` mazmuni tekshirilmaydi, istalgan fayl Telegramga jo‘natiladi.
4. *(O‘rta)* Bitta `KIRISH_KODI` hammaga umumiy; kod sizib chiqsa, kimligini bilib bo‘lmaydi va alohida o‘chirib bo‘lmaydi.

**Ishonchlilik**
1. Dublikat himoyasi yo‘q: `kamera.py` 15 s taymautdan keyin javobni ololmasa, hodisa yo‘qoladi yoki takrorlanadi.
2. `kamera.py` hodisa paytida HTTP so‘rovni asosiy siklda kutadi — kadrlar to‘xtab turadi.
3. Kamera uzilgani faqat konsolga yoziladi, hech kim bilmaydi. Heartbeat yo‘q.
4. `bot.py` sinxron SQLite’ni async sikl ichida chaqiradi (kichik yukda muammo emas).

**Mantiq**
1. AI natijasi avtomatik “Tasdiqlangan” deb yopiladi — “yakuniy qarorni inson qabul qiladi” tamoyiliga zid.
2. “Odam paydo bo‘ldi” o‘zi shubhali emas: ish vaqti, zona va smena bilan solishtirilmaydi.
3. Pitch-deckdagi “12/12 kamera”, “$4,250 oldi olingan zarar” kabi sonlar — namuna; ilovaga ko‘chirilmaydi.

## 3. Qaror

- **Backend:** Python 3.11+ / FastAPI / SQLAlchemy 2 / Alembic / PostgreSQL — bot ham Python bo‘lgani uchun.
- **Frontend:** React + TypeScript + Vite + Tailwind; yig‘ilgan holda FastAPI o‘zi tarqatadi (bitta port, Docker shart emas).
- **Bot saqlanadi.** `bot.py`ga integratsiya ulanadi: backend sozlanmagan bo‘lsa, bot **avvalgidek** ishlaydi.
- **Yagona haqiqat manbai — backend bazasi.** Bot xabarlarni backend navbatidan oladi va natijasini qaytaradi.
- **Demo — alohida tashkilot.** Demo va real yozuvlar tenant chegarasi bilan ajratiladi; demo tashkilotga kamera kaliti berilmaydi.

---

# 2.0 oldidan audit

**Sana:** 2026-12-23 · Mustaqil tekshiruvdan o'tgan 1.0 kodi ustida.

| Soha | 1.0 da nima bor edi | 2.0 da |
|---|---|---|
| Ishlaydigan qism | Hodisa → qaror zanjiri, 1C fayl importi, davomat, ish haqi, Face ID, Telegram bot | Saqlandi. 92 ta API amali mosligi testda |
| Demo | Bitta tashkilot, jonsiz namuna kadrlar | Haqiqiy video, model natijasi, ssenariylar, tiklash |
| Interfeys | Yorug' mavzu, umumiy boshqaruv paneli | Qorong'i mavzu, Umumiy ko'rinish, Jonli monitoring, bo'limlar alohida |
| Baza | 30 jadval | 37 jadval, 0002 va 0003 migratsiya, eskilari o'zgarmagan |
| Kamera | YOLOv8n, faqat odam, sinxron o'qish | Odam, transport, zona, jonli oqim, eng yangi kadr |
| Bot | `bot.py`, `integratsiya.py` | Xuddi shu bot. `baza.py`, `voqealar.py` va `/holat` bu loyihada hech qachon bo'lmagan |
| Model chegarasi | COCO sinflari, kichik obyekt topilmaydi | O'zgarmagan, [KAMERA-BOT.md](KAMERA-BOT.md)da yozilgan |

**Tuzatilgan muammolar:** eski Telegram tugmasi qarorni bekor qilardi; soati noto'g'ri qurilma hodisasi yo'qolardi; tasdiqsiz Face ID ish haqiga o'tardi; Telegram 5 daqiqa uzilsa xabar yo'qolardi; kamera o'chsa hech kim bilmasdi; ko'p parallel so'rovda server qotardi; sekin kompyuterda kamera kechikardi; parallel parol terish chegarani aylanib o'tardi.

**2.2 da:** YOLOv8n (AGPL) o'rniga YOLOX-Tiny (Apache-2.0) qo'yildi, litsenziya masalasi yopildi.

**Texnik qarz:** 2FA yo'q, Face ID chegaralari kalibrlanmagan, `kamera.py` navbati xotirada (kompyuter o'chsa yuborilmagan hodisa yo'qoladi), Windows uchun zaxira skripti yo'q, CI yo'q. To'liq ro'yxat: [XAVFSIZLIK.md](XAVFSIZLIK.md).

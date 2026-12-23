# Aqillik HR

**AI yordamida ombor kuzatuvi va jamoa boshqaruvi.** Kamera odam va transportni aniqlaydi, taqiqlangan zonaga kirishni sezadi. Har signal video dalil, smena va 1C hujjati bilan bitta hodisa kartasida bog'lanadi.

> **Asosiy qoida:** tizim dalilni ko'rsatadi, yakuniy qarorni menejer chiqaradi. Hech bir xodim avtomatik ayblanmaydi.

**Holati: demo MVP.** Taqdimot va cheklangan sinov uchun tayyor. Haqiqiy omborda ishlatishdan oldin [qolgan xavflar](docs/XAVFSIZLIK.md#qolgan-xavflar), [litsenziya](docs/XAVFSIZLIK.md#litsenziyalar) va [sinalmagan joylar](docs/TEST.md#nima-sinalmagan)ni o'qing.

| Imkoniyat | Holati |
|---|---|
| Odam, transport, zona buzilishi | Haqiqiy model va mantiq |
| Himoya vositasi (PPE), yiqilish | Faqat demo simulyatsiya, model yo'q |
| Hodisa, davomat, ish haqi, 1C fayl importi, Telegram | Ishlaydi |
| Face ID | Ishlaydi, har yozuv menejer tasdig'ini kutadi |
| Avtomatik AI hisobotlar (sayt, Telegram, PDF, Excel) | Ishlaydi. Izoh standart holatda server qoidalari bilan, AI modeli ixtiyoriy ulanadi |
| Telegram ogohlantirish: rasm, klip, tugmalar, shaxsiy sozlama, tinch soatlar | Ishlaydi, haqiqiy token bilan sinalmagan |
| Uch til (UZ, RU, EN), yorug' va qorong'i ko'rinish | Ishlaydi |
| Moliyaviy tahlil | Faqat demo tashkilotda. Bank, to'lov, soliq yo'q |

| Papka | Ichida |
|---|---|
| `backend/` | FastAPI, PostgreSQL, migratsiyalar, demo videolar, testlar |
| `frontend/` | React + TypeScript. `dist/` yig'ilgan, uni backend o'zi tarqatadi |
| `bot/` | Mavjud Telegram bot va kamera dasturi, saytga ulangan |
| `deploy/` | Server uchun systemd, Caddy va zaxira fayllari |
| `docs/` | Batafsil hujjatlar |

**Hujjatlar:** [Kamera va bot](docs/KAMERA-BOT.md) · [1C](docs/1C.md) · [AI hisobotlar](docs/AI-HISOBOT.md) · [Moliyaviy tahlil](docs/MOLIYA.md) · [Til va ko'rinish](docs/TIL-VA-KORINISH.md) · [Serverga qo'yish va zaxira](docs/DEPLOY.md) · [Xavfsizlik](docs/XAVFSIZLIK.md) · [Testlar](docs/TEST.md) · [API](docs/API.md) · [Baza sxemasi](docs/BAZA.md) · [Audit](docs/AUDIT.md) · [Yakuniy hisobot](docs/HISOBOT.md)

---

## Ishga tushirish

Kerak bo'ladi: **Python 3.11–3.13**, **PostgreSQL 14+** (16 da sinalgan). Node.js 22.22+ faqat interfeysni o'zgartirsangiz kerak, yig'ilgan nusxa arxivda bor.

### 1. Baza

Linux:

```bash
sudo -u postgres psql -c "CREATE ROLE aqillik LOGIN PASSWORD 'KUCHLI_PAROL'" -c "CREATE DATABASE aqillik OWNER aqillik"
```

Windows (PowerShell, PostgreSQL o'rnatilgach; versiya raqamini o'zingiznikiga almashtiring):

```powershell
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U postgres -c "CREATE ROLE aqillik LOGIN PASSWORD 'KUCHLI_PAROL'" -c "CREATE DATABASE aqillik OWNER aqillik"
```

### 2. Backend

Linux:

```bash
cd backend
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.lock.txt
cp .env.example .env
```

Windows (PowerShell):

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.lock.txt
copy .env.example .env
```

`Activate.ps1` ruxsat bermasa, bir marta bajaring: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

`.env` faylida `DATABASE_URL` ichidagi `PAROL` o'rniga bazaga bergan parolingizni yozing. Keyin jadvallar va birinchi tashkilot yaratiladi:

```bash
alembic upgrade head
```

```bash
python -m app.cli create-org --name "Kompaniya nomi" --email ega@kompaniya.uz --full-name "Ism Familiya"
```

Parol so'raladi (kamida 10 belgi).

**Taqdimot uchun demo tashkilot.** Kamera, Telegram va internet kerak emas:

```bash
python -m app.cli seed-demo --email demo@kompaniya.uz
```

### 3. Sayt

```bash
uvicorn app.main:app --port 8000
```

Brauzerda oching: <http://localhost:8000>. Yangi tashkilotda **Ishga tushirish** ro'yxati keyingi qadamlarni ko'rsatadi: ombor, smena va xodimlar, kamera, kalit, 1C fayli.

### Taqdimot tartibi (10 daqiqa)

1. Demo hisob bilan kiring. *Umumiy ko'rinish*: to'rtta asosiy raqam, oxirgi signallar, bugungi davomat. 24 soatlik tasma *Hodisalar → Kun tahlili*da.
2. *Jonli monitoring*: "Asosiy zal". Odam qutilari va zonaga kirish signali video bilan birga chiqadi. "Yuklash hovlisi"da transport.
3. **Kaska yo'q** yoki **Yiqilish** tugmasi: simulyatsiya, DEMO belgisi bilan.
4. Signalni oching: video dalil, smena, 1C hujjati, qaror.
5. *Xodimlar*: bitta xodimni oching, oylik kalendar va kunbay hisob. *Moliyaviy ko'rinish → Omborda nomuvofiqlik*: hodisa, xavf bahosi, tasdiqlash, zarar taklifi, tasdiq. Natija faqat oxirida o'zgaradi.
6. *Ish haqi → Yakunlash*: xarajatga bir marta tushadi.
7. **Demoni tiklash**: hammasi boshiga qaytadi.

### 4. Bot va kamera

[docs/KAMERA-BOT.md](docs/KAMERA-BOT.md) bo'yicha ulanadi. Botning eski `.env` fayli va Telegram foydalanuvchilari saqlanib qoladi.

### Interfeysni o'zgartirish

```bash
cd frontend
npm ci
npm run dev
```

`http://localhost:5173` ochiladi, API so'rovlari 8000-portga uzatiladi. Tayyor bo'lgach `npm run build`.

---

## Rollar

| Rol | Nima qiladi |
|---|---|
| Egasi, Direktor | Hammasi. Direktor egani o'zgartira olmaydi |
| Menejer | Hodisa bo'yicha qaror, kameralar, hujjatlar, davomat. Zarar taklifini yuboradi. Ish haqi va moliyani ko'rmaydi |
| HR menejer | Xodimlar, stavka, davomat, Face ID |
| Hisobchi | Ish haqi, hujjatlar, moliya va tasdiqlash. Kamera va hodisalarni ko'rmaydi |
| Kuzatuvchi | Faqat ko'rish. Dalil rasmlari va ish haqi yopiq |

To'liq jadval: [docs/API.md](docs/API.md#rollar-va-ruxsatlar). Cheklov serverda tekshiriladi, menyu faqat shunga moslashadi.

## Ish haqi qoidasi

Hisob **kunbay**. Soat pulga ko'paytirilmaydi, faqat kunning to'liq yoki yarim ekanini aniqlaydi.

```
kunlik stavka:  stavka × ishlangan kunlar + bonus − ushlanma
oylik maosh:    (maosh ÷ shu oydagi ish kunlari) × ishlangan kunlar + bonus − ushlanma
```

- 6 soat va undan ko'p ishlangan kun to'liq (1), 3 soatdan boshlab yarim (0,5), undan kami hisoblanmaydi. Chegaralar *Sozlamalar → Qoidalar*da.
- Oydagi ish kunlari xodimning smenasi jadvalidan olinadi. Smenasi yo'q bo'lsa, dushanba–shanba.
- Faqat **tasdiqlangan** davomat hisoblanadi. Ochiq qolgan yoki tasdiq kutayotgan yozuv bo'lsa, davr yakunlanmaydi.
- Stavka sanadan boshlab amal qiladi. Yakunlangan davr o'zgarmaydi. Tizim **pul o'tkazmaydi** va soliq hisoblamaydi.

**2.2 dan yangilasangiz:** soatlik stavkalar avtomatik kunlikka aylanadi (soatlik × smenadagi ish soati) va "Tekshiring" belgisini oladi. Shartnomaga mosligini ko'rib, yangi stavka kiriting. Yakunlangan eski davrlar soatbay formulasi bilan qoladi.

## Muammo bo'lsa

| Belgi | Sabab va yechim |
|---|---|
| `connection refused` yoki `password authentication failed` | PostgreSQL ishlamayapti yoki `.env`dagi `DATABASE_URL` paroli noto'g'ri |
| `relation "..." does not exist` | `alembic upgrade head` bajarilmagan |
| Sayt o'rniga `Manzil topilmadi` | `frontend/dist` yo'q. `cd frontend && npm ci && npm run build` |
| Kirgandan keyin yana login chiqadi | `ENVIRONMENT=production`da cookie faqat HTTPS bilan ishlaydi. HTTPS qo'ying yoki sinov uchun `development` qiling |
| "Urinishlar juda ko‘p" | 5 marta xato parol kiritilgan. 15 daqiqa kuting |
| Kamera "Hali ulanmagan" | `KAMERA_NOMI` saytdagi kamera nomi yoki kodi bilan bir xil emas, yoki kalit turi "Kamera" emas |
| Kamera "Aloqa yo'q" | `kamera.py` to'xtagan yoki kompyuter internetdan uzilgan. 90 soniya signal kelmasa shunday chiqadi |
| Bot "Ulanmagan" | `bot.py` ishlamayapti, `AQILLIK_API_URL` yoki `AQILLIK_BOT_KEY` noto'g'ri |
| "Telegram bot tokenini qabul qilmadi" | Bot kompyuteridagi `.env`da `BOT_TOKEN` noto'g'ri yoki BotFather'da almashtirilgan |
| Telegram xabari kelmadi | *Telegram xabarlari*da aniq sabab va urinishlar soni bor |
| Telegramda "Saytda ochish" tugmasi yo'q | `PUBLIC_URL` localhost yoki IP. Telegram faqat domenli manzilni tugma qiladi |
| Sayt "Ma'lumotlar bazasi vaqtincha javob bermayapti" deydi | PostgreSQL to'xtagan. Qaytgach sayt o'zi davom etadi |
| Demo sahifalarida "Demo ma'lumotlari eski" | **Demoni tiklash**ni bosing |
| Klip yo'q, faqat rasm | Kamera kompyuterida `ffmpeg` yo'q |
| Arxivdan `.webm` tushyapti, MP4 emas | Server kompyuterida `ffmpeg` yo'q. O'rnatilsa, MP4 ga o'zi o'tkazadi |
| Bir xil signal Telegramga ikkinchi marta kelmadi | Takror pauzasi (standart 60 soniya). Hodisa saytda bor, oldingi xabarda takror soni ko'rinadi. *Sozlamalar → Qoidalar*da o'zgaradi |
| Face ID "hozir ishlamaydi" | Sahifadagi sababni o'qing: kalit yoki modul o'rnatilmagan |
| Brauzer veb-kamerani ochmayapti | Brauzer kameraga faqat HTTPS yoki `localhost`da ruxsat beradi |
| `Serverda kutilmagan xato. Kod: ab12cd34` | Server jurnalidan shu kodni qidiring |

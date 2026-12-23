# Testlar

Hammasi haqiqiy PostgreSQL bilan ishlaydi. Faqat uchta tashqi xizmat soxta: Telegram, 1C va AI modeli serverlari. Aniqlash modeli loyihaning ichida. `FACE_SAMPLES` berilsa, "o'tkazib yuborilgan" test qolmaydi.

| To'plam | Nimani tekshiradi | Natija |
|---|---|---|
| `backend/tests/test_unit.py` | Smena, kunbay hisob, pul, solishtirish, import qoidalari | 51 ta o'tdi |
| `backend/tests/test_i18n.py` | Uch til: lug'atlar to'liqligi, qoida yozadigan har jumla, xatolar, PDF, Excel, Telegram, AI taqiqlari | 10 ta o'tdi |
| `backend/tests/test_alerts.py` | Takror pauzasi, tinch soatlar, shaxsiy tanlov, tugmalar, klip, parallel signallar | 8 ta o'tdi |
| `backend/tests/test_daily.py` | Kalendar, kunbay hisob, rolga ko'ra ko'rinish, sozlama, bosh sahifa | 5 ta o'tdi |
| `backend/tests/test_archive.py` | Yuklab olish: ruxsat, audit, fayl nomi, ZIP oralig'i, MP4 | 6 ta o'tdi |
| `backend/tests/test_auth_security.py` | Kirish, rollar, CSRF, begona tashkilot, fayllar, audit, parallel parol terish, hajm chegarasi | 44 ta o'tdi |
| `backend/tests/test_flows.py`, `test_parallel.py` | Hodisa, kamera, davomat, ish haqi, eksport, 200 parallel so'rov | 31 ta o'tdi |
| `backend/tests/test_integrations.py` | Bot navbati, qayta urinish, 1C adapteri (soxta server) | 24 ta o'tdi |
| `backend/tests/test_surveillance.py` | Kuzatuv, zona mantiqi, jonli oqim, demo ajratilgani, PPE va yiqilish **demo** ekani | 23 ta o'tdi |
| `backend/tests/test_finance.py` | Formula, hayot sikli, ish haqi bir marta, hodisadan zarargacha, ruxsatlar | 15 ta o'tdi |
| `backend/tests/test_reports.py` | AI hisobotlar: aniq raqam, jadval, uzilish, takror, rol va kanal mosligi, AI matnini rad etish, har tilda alohida tekshirish | 58 ta o'tdi |
| `backend/tests/test_contract.py` | v1.0 API mosligi, xato shakli, baza uzilishi, TypeScript tiplari | 5 ta o'tdi |
| `backend/tests/test_faceid_real.py` | Haqiqiy modellar bilan tanish va tiriklik | 1 ta o'tdi |
| `bot/tests/test_bot.py` | Haqiqiy `bot.py` jarayoni: eski rejim, tugmalar, 429/403, sayt va Telegram uzilishi, klip, pauza, menejer tili, PDF va Excel hisobot | 12 ta o'tdi |
| `bot/tests/test_detektor.py` | Haqiqiy model, haqiqiy kadr: odam va transport soni, quti joyi, bo'sh kadr, demo qutilar mosligi, AGPL kutubxona yo'qligi | 17 ta o'tdi |
| `bot/tests/test_kamera.py`, `test_kuzatuv.py` | Haqiqiy YOLOX, to'liq zanjir: odam, transport, zona, jonli tasvir, klip | 3 ta o'tdi |
| `frontend/e2e/` | Brauzerda qabul ssenariysi, 20 qadamli taqdimot, moliya, rollar, telefon, planshet, klaviatura, Face ID, AI hisobotlar, til, mavzu, kalendar, yuklab olish | 39 ta o'tdi |

**Jami 352 ta.** 281 backend, 32 bot va kamera, 39 brauzer. Oxirgi to'liq ishga tushirish: 2026-12-23, Ubuntu, Python 3.13, PostgreSQL 16, Chromium.

**158 yoki 159?** 1.0 versiyada 159 ta edi: `test_bot.py`da 5 ta test bor, bir hisobotda 4 deb yozilgan. Model va surat fayllari berilmasa 153 ta o'tardi, 6 tasi o'tkazib yuborilardi. Ulardan ikkitasi yangi qoidaga almashtirildi, chunki tekshiruvda xato deb topilgan xatti-harakatni talab qilardi: yaroqsiz rasmli hodisani butunlay rad etish (endi hodisa saqlanadi, fayl yo'q) va Telegram uzilganda 8 urinishdan keyin to'xtash (endi 48 soat urinadi). Qolgan hammasi saqlangan.

**3.0 da o'zgargan testlar.** Ish haqi soatbaydan kunbayga o'tgani uchun kutilgan summalar yangi formulaga almashtirildi. Bosh sahifa va menyu testlari yangi joylashuvga moslandi. Telegramdagi "Tekshiruvga olish" tugmasi "Ko'rildi" bo'ldi. Yetkazish testlarida takror pauzasi 0 qilingan, pauzaning o'zi alohida testda.

## Qo'shimcha tekshiruvlar

| Tekshiruv | Natija |
|---|---|
| Ikki ishchili server, jadval vaqtida `kill -9`, ikki marta qayta yoqish | 3 hisobot, 3 xabar, takror yo'q |
| Excel formulalari LibreOffice'da qayta hisoblandi | Hammasi nusxadagi raqamga mos, xato katak yo'q |
| v1.0 va v2.2 bazasini yangilash | Ma'lumotli bazada o'tdi, orqaga va qayta oldinga ham. 2.2 da yakunlangan soatbay davr summasi o'zgarmadi |
| Rol × amal | 645 ta juftlik, hujjatdagi jadvaldan farq yo'q |
| Begona tashkilot identifikatori | 55 amaldan 55 tasi `404`, ma'lumot o'zgarmadi |
| 40 ta parallel xato parol | 5 tasi tekshirildi, qolgani `429` |
| Uzunligi aytilmagan 400 MB so'rov | 54 MB da to'xtadi, `413` |
| Taqdimot ssenariysi ketma-ket ikki marta | Ikkalasi ham to'liq o'tdi |
| Kamera zanjiri tezligi (4 yadro, videokartasiz, 960×540) | 17–20 kadr/s bitta kamera, YOLOX-Tiny bilan. RTSP'da hodisa 0,1 s da, uzilishdan keyin o'zi tiklandi |
| Eski va yangi model taqqoslashi | 490 ta 16:9 COCO kadri va 500 ta odamsiz xona: [bot/modellar/README.md](../bot/modellar/README.md) |
| Litsenziyalar | 107 ta kutubxona ko'rildi: AGPL va GPL yo'q. `psycopg` LGPL-3.0, o'zgartirilmagan holda ishlatiladi |

## Nima sinalmagan

- **Jismoniy IP kamera.** RTSP mahalliy sinov serveri va video oqimi bilan sinalgan.
- **Haqiqiy Telegramda yetkazish** (haqiqiy token kerak). Haqiqiy serverga ulanish va yaroqsiz tokenga javobi sinalgan.
- **Haqiqiy AI modeli** (kalit kerak). Adapter soxta serverda sinalgan: to'g'ri matn, to'qilgan raqam, ayblov, rad javobi, uzilish.
- **Haqiqiy 1C bazasi** (manzil va login kerak).
- **Haqiqiy Face ID terminali, veb-kamera va jonli odam.** Brauzer oqimiga suratdan yasalgan video berilgan.
- **Aniqlik foizi.** Modellar sizning omboringiz yozuvida o'lchanmagan.
- **Rus va ingliz matnlari** ona tilida so'zlashuvchi odam tomonidan ko'rilmagan. Tarjimasiz matn, raqam yo'qolishi va kontrast avtomatik tekshirilgan.
- Bir kompyuterda uzoq muddat ishlaydigan bir nechta kamera, Safari, Firefox.
- Himoya vositasi va yiqilish testlari faqat **demo simulyatsiya** to'g'ri belgilanganini tekshiradi. Aniqlash modeli yo'q.

## Ishga tushirish

Test bazasi (nomi albatta `aqillik_test` bilan boshlansin, test uni tozalaydi):

```bash
sudo -u postgres createdb -O aqillik aqillik_test
```

```bash
cd backend && pip install -r requirements-dev.txt && TEST_DATABASE_URL=postgresql+psycopg://aqillik:PAROL@127.0.0.1:5432/aqillik_test python -m pytest
```

Bot va kamera (bot venv'ida `pip install pytest requests`):

```bash
cd bot && BACKEND_PYTHON=../backend/.venv/bin/python TEST_DATABASE_URL=postgresql+psycopg://aqillik:PAROL@127.0.0.1:5432/aqillik_test_bot python -m pytest tests
```

Brauzer (avval `npm run build`; brauzer bir marta: `npx playwright install chromium`):

```bash
cd frontend && BACKEND_PYTHON=$PWD/../backend/.venv/bin/python BOT_PYTHON=$PWD/../bot/.venv/bin/python TEST_DATABASE_URL=postgresql+psycopg://aqillik:PAROL@127.0.0.1:5432/aqillik_test_e2e npm run test:e2e
```

Bot testini bir vaqtda bir nechta model bilan yurgizmang: protsessor talashib, kutish vaqti tugaydi.

`FACE_SAMPLES` berilmasa, Face ID modeli testi o'tkazib yuboriladi. `FACE_SAMPLES` papkasi: `real1.jpg`, `real2.jpg` (bir odam), `other.jpg`, `spoof1.jpg`. Suratlar arxivga kiritilmagan.

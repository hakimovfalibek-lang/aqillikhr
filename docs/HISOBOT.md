# Aqillik HR 3.0 — yakuniy muhandislik hisoboti

**Sana:** 2026-12-23 · **Holati:** demo MVP. Taqdimot va cheklangan sinov uchun tayyor, haqiqiy omborda to'liq ishlatishga **hali tayyor emas** (7-bo'lim).

## 1. Arxitektura

```
kamera.py (YOLOX, tracker, zona) ──hodisa──► bot.py ──► FastAPI ──► PostgreSQL ◄── React sayt
        └── jonli kadr va qutilar ─────────────────────► FastAPI ──oqim──► brauzer
                                        Telegram ◄── bot.py ◄── navbat (PostgreSQL)
```

- Bitta server jarayoni sayt va API'ni beradi. Docker va qo'shimcha xizmat yo'q.
- Biznes yozuvlarining yagona manbai PostgreSQL (40 jadval). Botning SQLite fayliga faqat botning o'zi yozadi.
- Kuzatuv mantiqi (`tahlil.py`) kamera dasturida va demoda aynan bir xil fayl, test buni tekshiradi.
- API: 153 amal. 1.0 dagi 92 tasi o'zgarishsiz ishlaydi, test bilan muzlatilgan.

## 2. Bajarilgan ishlar

| Modul | Nima qo'shildi |
|---|---|
| Jonli monitoring | Alohida sahifa: video ustida sinxron qutilar, signal oqimi, soatlik grafiklar, AI holati, zona muharriri |
| Umumiy ko'rinish (3.0) | To'rtta asosiy raqam, oxirgi signallar kadri bilan, AI hisobot xulosasi, bugungi davomat, tezkor amallar. Tasma va 14 kunlik grafik *Hodisalar → Kun tahlili*ga ko'chdi |
| Hodisa kartasi | Dalil → aniqlash → smena → 1C → qaror zanjiri, moliyaviy ta'sir |
| Moliyaviy tahlil (demo) | Daromad, xarajat, sex va ombor natijasi, tasdiq, storno, ish haqi va hodisa bilan bog'lanish |
| Yangi sahifalar | Video arxiv, smenalar, ombor ko'rinishi, 1C solishtirish, hisobotlar, bildirishnomalar, foydalanuvchilar, Telegram |
| **AI hisobotlar (2.1)** | Kunlik, haftalik, oylik va kritik hisobotlar o'zi tuziladi. Bitta o'zgarmas nusxadan sayt, Telegram, PDF, Excel. Batafsil: [AI-HISOBOT.md](AI-HISOBOT.md) |
| **Til va ko'rinish (3.0)** | O'zbek, rus, ingliz: sayt, xatolar, hisobot, PDF, Excel, Telegram. Yorug' va qorong'i rejim. Batafsil: [TIL-VA-KORINISH.md](TIL-VA-KORINISH.md) |
| **Telegram ogohlantirish (3.0)** | Rasm va matn darrov, klip javob bo'lib. Ko'rildi, Tasdiqlash, Soxta signal, Saytda ochish. Takror pauzasi, kamera va tur tanlovi, tinch soatlar |
| **Kunbay ish haqi (3.0)** | Kunlik stavka yoki oylik maosh ÷ ish kunlari. To'liq va yarim kun, oylik kalendar. Soat pulga ko'paytirilmaydi |
| **Arxivdan yuklab olish (3.0)** | Rasm, klip, WebM → MP4, vaqt oralig'i ZIP. Har yuklash auditda |
| API barqarorligi | Vaqt chegarasi, faqat o'qishni qayta urinish, baza uzilsa `503`, shartnoma testlari |
| Demo | To'rtta haqiqiy video, ssenariylar, ikki yillik moliya tarixi, bitta tugma bilan tiklash |

## 3. Haqiqiy AI

| Imkoniyat | Tasdiqlangani |
|---|---|
| Odam | YOLOX-Tiny (Apache-2.0), video va RTSP oqimida. Hodisa, rasm, klip saytga yetib keldi |
| Transport | Yengil avto videoda. Yuk mashinasi, avtobus, mototsikl, velosiped sinfi modelda bor. Forklift **yo'q** |
| Zona buzilishi | Obyekt chizilgan chegarani kesib o'tganda bitta hodisa, to'g'ri dalil bilan |

O'lchangan: 4 yadroli, videokartasiz kompyuterda bitta kamera 17–20 kadr/s. Aniqlik foizi **o'lchanmagan** va saytda ko'rsatilmaydi: "ishonch" modelning bitta qutiga bergan balli, xolos.

**AI hisobot izohi:** standart holatda server qoidalari yozadi va shunday belgilanadi. Claude adapteri tayyor, lekin haqiqiy kalit bilan sinalmagan. Raqamlarni ikkala holatda ham server hisoblaydi.

## 4. Faqat demo

- **Himoya vositasi (PPE) va yiqilish.** Model yo'q. Tugma namuna hodisa yaratadi, u hamma joyda "DEMO — simulyatsiya" deb yoziladi. Haqiqiy tashkilotda ishlamaydi.
- **Moliyaviy tahlil.** Faqat demo tashkilotda, namuna yozuvlar bilan.
- **Demo skaner miqdori.** Kamera qutilarni sanamaydi, son namunaviy.
- **Face ID demo tugmasi.** Yuz tahlil qilmaydi. Haqiqiy modul alohida o'rnatiladi va har yozuvi menejer tasdig'ini kutadi.

## 5. Integratsiyalar

| | Holati |
|---|---|
| Telegram bot | Kod va navbat ishlaydi, soxta Telegram serverida sinalgan. Haqiqiy token bilan yetkazish sinalmagan |
| 1C | CSV va Excel importi ishlaydi. OData adapteri bor, haqiqiy 1C bazasida sinalmagan |
| Kamera | Mahalliy RTSP serverida sinalgan. Jismoniy kamerada sinalmagan |
| Bank, soliq, buxgalteriya | Yo'q (doiradan tashqari) |

## 6. Testlar

352 ta, hammasi o'tdi: 281 backend, 32 bot va kamera, 39 brauzer. Batafsil: [TEST.md](TEST.md).

## 7. Qolgan cheklovlar

1. Modellar mijoz omborida o'lchanmagan. 720p kadrda bo'yi 100 pikseldan past odam ba'zan, 50 dan pasti deyarli topilmaydi: kamerani yaqinroq qo'ying.
2. Ish vaqti tugaganda kadrda turgan odam uchun yangi signal chiqmaydi. Yechim: "Ish vaqtidan tashqari" zonasi.
3. Face ID chegaralari kalibrlanmagan, tiriklik tekshiruvi sertifikatlanmagan. Terminal uchun alohida rol yo'q.
4. Ikki bosqichli kirish yo'q. Baza administratori audit jurnalini tozalay oladi.
5. `kamera.py` navbati xotirada: kompyuter o'chsa, yuborilmagan hodisa yo'qoladi.
6. Moliyada yozuvni kiritgan odam uni o'zi tasdiqlay oladi.
7. Avtomatik hisobot haqiqiy Telegram va haqiqiy AI modeli bilan sinalmagan. Haqiqiy tashkilotda unda daromad va xarajat bo'lmaydi, chunki moliya moduli demo.
8. Rus va ingliz matnlarini ona tilida so'zlashuvchi mutaxassis ko'rib chiqmagan.
9. Eski soatlik stavkadan chiqarilgan kunlik stavka taxminiy: shartnoma bilan solishtirilmaguncha "Tekshiring" belgisi turadi.
10. Kamera yozuvi uzluksiz saqlanmaydi: vaqt oralig'i bo'yicha faqat hodisa rasm va kliplari yuklanadi.
11. Windows uchun zaxira skripti va avtomatik CI yo'q. Mustaqil penetratsion test o'tkazilmagan.

To'liq ro'yxat: [XAVFSIZLIK.md](XAVFSIZLIK.md).

## 8. O'rnatish

[README](../README.md#ishga-tushirish): baza, backend, `alembic upgrade head`, `seed-demo`, `uvicorn`. Arxivdan toza papkada shu tartibda o'rnatib tekshirilgan. 1.0 dan yangilash: [DEPLOY.md](DEPLOY.md#yangilash).

## 9. Keyingi yo'l

1. **Sotishdan oldin:** bitta haqiqiy omborda jismoniy kamera, Telegram va 1C bilan sinov.
2. **Sinov davrida:** mijoz yozuvida aniqlikni o'lchash, Face ID chegarasini sozlash, 2FA, kamera navbatini diskka yozish.
3. **Keyin:** PPE va forklift uchun o'z modeli, moliyani haqiqiy manbaga ulash (ikki kishilik tasdiq bilan), CI va kuzatuv.

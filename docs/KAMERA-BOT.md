# Kamera va Telegram botni ulash

```
kamera.py ──rasm, matn──► bot.py ──► Aqillik HR (baza) ──navbat──► bot.py ──► Telegram
    │                                    ▲
    └── holat, klip, bot o'chsa hodisa ──┘
```

- Hodisa avval bazaga yoziladi, keyin Telegramga chiqadi. Saytda ham, botda ham **bitta yozuv** ko'rinadi.
- Sayt o'chib qolsa, bot xabarni avvalgidek o'zi yuboradi va hodisani diskda saqlab, sayt qaytgach uzatadi. Har xabar uchun yuborilgani yozib boriladi, shuning uchun takror kamdan-kam: faqat bot Telegramga yuborib, yozib ulgurmasdan o'chirilsa.
- Telegram ishlamay tursa, saytdagi navbat 48 soat davomida qayta urinadi.
- **Botni server kompyuterida ishlating.** Kamera kompyuterida tursa, u yerda tok o'chganda ogohlantirish ham chiqmaydi.
- `AQILLIK_API_URL` bo'sh bo'lsa, bot butunlay avvalgidek mustaqil ishlaydi.

## 1. Saytda

1. *Kameralar → Kamera qo'shish*. Nomi `KAMERA_NOMI` bilan **bir xil** bo'lsin (yoki kodini yozing).
2. *Integratsiyalar → Kalit yaratish*. Ikkita kalit kerak: **Kamera** va **Telegram bot**. Kalit bir marta ko'rsatiladi.

## 2. Bot kompyuterida

Mavjud bot papkangizdagi `bot.py` va `kamera.py`ni yangisi bilan almashtiring, yoniga `integratsiya.py`, `yuboruvchi.py`, `tahlil.py`, `detektor.py` va `modellar` papkasini qo'ying. Model papkada tayyor, internetdan hech narsa yuklanmaydi. **`.env` va bot bazasi (`*.db`) o'z joyida qolsin.** `.env`ga qo'shing:

```
AQILLIK_API_URL=https://hr.kompaniya.uz
AQILLIK_INGEST_KEY=...   # "Kamera" kaliti
AQILLIK_BOT_KEY=...      # "Telegram bot" kaliti
```

```bash
pip install -r requirements.txt
```

```bash
python bot.py
```

```bash
python kamera.py
```

Model ishlashini kamerasiz tekshirish: `python detektor.py rasm.jpg`. Topilgan obyektlar va tezlik chiqadi. Bir kompyuterda bir nechta kamera bo'lsa, har birining `.env`ida `DETEKTOR_OQIM` bilan yadro sonini bo'lib bering.

Qisqa klip uchun `ffmpeg` kerak. Windows: `winget install Gyan.FFmpeg`. Ubuntu: `sudo apt install ffmpeg`. Kerak bo'lmasa `KLIP=0`.

## 3. Rahbarni ulash

*Telegram xabarlari → Mening Telegramimni ulash*. Chiqqan `/start KOD` buyrug'ini botga yuboring. Kod 15 daqiqa yashaydi va bir marta ishlaydi. Shundan keyin tugmalar sizning nomingizdan saytga yoziladi.

Umumiy `KIRISH_KODI` bilan ulangan eski foydalanuvchilar xabar olishda davom etadi. Kimligi noma'lum bo'lgani uchun ularga qaror tugmalari chiqmaydi. O'z kodi bilan qayta ulansa, chiqadi.

### Ogohlantirish xabari

Hodisa saytga yozilishi bilan menejerga rasm (qutilar bilan) va matn boradi: nima bo'ldi, kamera, zona, aniq vaqt, xavf darajasi. Matn menejer tilida. Klip 6–10 soniyadan keyin tayyor bo'ladi va shu xabarga javob bo'lib keladi: ogohlantirish klipni kutmaydi.

| Tugma | Nima qiladi |
|---|---|
| **Ko'rildi** | Hodisa "Tekshiruvda" bo'ladi va shu menejerga biriktiriladi. Tugma **Tasdiqlash**ga almashadi |
| **Tasdiqlash** | Hodisa "Tasdiqlangan". Ikki bosqich atayin: bitta tasodifiy tegish buzilishni tasdiqlab qo'ymaydi |
| **Soxta signal** | Hodisa "Noto'g'ri signal" |
| **Normal jarayon** | Rejadagi ish, hodisa yopiladi |
| **1C qayta tekshirish** | Faqat tovar harakatida |
| **Saytda ochish** | Hodisa kartasi. `/events/{id}` manzili ham ishlaydi |

**Takror pauzasi.** Bitta kameradan bir xil turdagi signal 60 soniya ichida takrorlansa, yangi xabar yuborilmaydi: oldingi xabarda "Takror: +3" chiqadi. Hodisalarning o'zi saytda to'liq yoziladi. Darajasi yuqoriroq signal pauzani kutmaydi. *Sozlamalar → Qoidalar*da o'zgaradi, 0 bo'lsa o'chiq.

**Kim nimani oladi.** *Telegram xabarlari → Sozlash*: kameralar, hodisa turlari, tinch soatlar, AI hisobotlar. Har kim o'zinikini, direktor hammanikini sozlaydi. Tinch soatda xabar yo'qolmaydi, soat tugashi bilan yetkaziladi. Kritik signal standart holatda baribir darrov keladi.

**Yetkazib bo'lmasa** (internet, Telegram xatosi) navbat 48 soat davomida qayta urinadi. Kamera aloqasi uzilsa, server o'zi hodisa ochadi va shu yo'l bilan xabar beradi.

Kod: xabarni bot saytdagi navbatdan oladi va `integratsiya.py` yuboradi. `yuboruvchi.py` esa kamera dasturining yordamchisi: hodisa, rasm va klipni saytga uzatadi.

Bot buyruqlari: `/bugun`, `/hisobot`, `/tekshiruvdagilar`, `/oxirgi`, `/oxirgi_video`, `/stop`.

## Kamera manzili

`KAMERA_URL` — `0` (USB kamera), fayl yoki RTSP:

```
KAMERA_URL=rtsp://login:parol@192.168.1.64:554/...
```

RTSP yo'li ishlab chiqaruvchiga bog'liq, kamera hujjatidan oling. Parol faqat shu kompyuterda qoladi, saytga yuborilmaydi. Har kamera uchun alohida `kamera.py` jarayoni va alohida `KAMERA_NOMI` ishlating.

Saytdagi *Kameralar → Qanday ulanadi* oynasi `.env` qatorlarini tayyorlab beradi. Login va parol brauzerning o'zida qoladi, serverga yuborilmaydi.

## Nima aniqlanadi

| Turi | Holati | Qanday |
|---|---|---|
| Odam | **Haqiqiy model** | YOLOX-Tiny ([bot/modellar](../bot/modellar/README.md)), har kadrda. 5 kadr ketma-ket ko'rinsa hodisa |
| Transport | **Haqiqiy model** | Yengil avto, yuk mashinasi, avtobus, mototsikl, velosiped. Faqat yuklangan model biladigan sinflar. Forklift va arava **yo'q** |
| Zona buzilishi | **Haqiqiy mantiq** | Kuzatilgan obyektning yerga tekkan nuqtasi saytda chizilgan ko'pburchak chegarasini 3 kadr davomida kesib o'tsa. Kirish, chiqish yoki ikkalasi, takror oralig'i sozlanadi |
| Himoya vositasi (PPE), yiqilish | **Faqat demo** | Model yo'q. Demo tashkilotdagi tugma namuna hodisa yaratadi. Haqiqiy tashkilotda va qurilmadan qabul qilinmaydi (`422`) |

Sozlama saytda: *Kameralar → Tahrirlash* (sinflar, ishonch chegarasi) va *Kameralar → Zonalar*. `kamera.py` o'zgarishni 10 soniya ichida oladi. Sayt ulanmagan bo'lsa, faqat odam aniqlanadi, avvalgidek.

`kamera.py` quti sonini, yo'nalishni va mahsulot kodini **aniqlamaydi**, odamning kimligini ham aytmaydi. Shuning uchun bunday hodisada hujjat holati "Qo'lda tekshirish kerak" bo'ladi. Shtrix-kod skaneri yoki tarozi quyidagi maydonlarni yuborsa, avtomatik solishtirish ishlaydi.

**Ma'lum chegaralar:** 720p kadrda bo'yi 100 pikseldan past odam ba'zan, 50 dan pasti deyarli topilmaydi. Tepadan juda yaqin olingan mashina ham o'tkazib yuborilishi mumkin. Ish vaqti tugaganda allaqachon kadrda turgan odam uchun yangi "paydo bo'ldi" hodisasi chiqmaydi: "Ish vaqtidan tashqari" amal qiladigan zona chizing. Aniqlik foizi sizning omborda o'lchanmagan, shu sababli saytda ham ko'rsatilmaydi.

## Jonli tasvir

Brauzer RTSP'ni ocha olmaydi. Shuning uchun `kamera.py` kadrni qutilari bilan saytga uzatadi (`POST /api/v1/ingest/live`), sayt uni ko'rayotgan foydalanuvchiga oqim qilib beradi. Hech kim ko'rmayotgan bo'lsa, faqat holat ketadi, kadr yuborilmaydi. Ko'rilayotganda sekundiga 8 kadrgacha, taxminan 0,3–0,8 MB/s chiqish tezligi kerak.

| Belgi | Ma'nosi |
|---|---|
| LIVE | Hozir haqiqiy kadr kelyapti |
| ULANMOQDA | Kamera dasturi tirik, lekin kadr hali kelmadi |
| OFFLINE | 90 soniyadan beri signal yo'q yoki kamera xatosi |
| SOZLANMAGAN | Kamera yozuvi bor, hali biror marta ulanmagan |
| DEMO | Demo video. Hech qachon LIVE deb ko'rsatilmaydi |

## Boshqa qurilma ulash

`POST /api/v1/ingest/events`, `multipart/form-data`, sarlavhalar: `X-API-Key`, `Idempotency-Key` (takror yuborilganda bitta yozuv qoladi).

| Maydon | Izoh |
|---|---|
| `kamera`, `matn` | majburiy |
| `rasm`, `video` | JPEG/PNG/WEBP 5 MB gacha, MP4/WebM 50 MB gacha |
| `vaqt` | ISO 8601, masalan `2026-12-22T21:15:00+05:00` |
| `turi` | `person_appeared`, `person_left`, `vehicle_detected`, `zone_breach`, `goods_movement`, `camera_error`, `other` |
| `obyekt`, `trek`, `qutilar`, `zona_id` | aniqlangan sinf, kuzatuv raqami, kadrdagi qutilar (JSON, 0..1 ulushda), buzilgan zona |
| `qurilma_vaqti` | qurilmaning hozirgi soati. Noto'g'ri bo'lsa server farqni to'g'rilaydi, hodisa yo'qolmaydi |
| `yonalish` | `incoming` yoki `outgoing` |
| `miqdor`, `mahsulot_kodi`, `xodim_kodi` | hujjat bilan solishtirish uchun |
| `ishonch` + `model` | faqat model qaytargan haqiqiy qiymat, 0..1. Bo'lmasa saytda "Qurilma yubormagan" yoziladi |

## Hodisa darajasi

| Daraja | Qachon |
|---|---|
| Kritik | Ish vaqtidan tashqari harakat; zona buzilishi (zona sozlamasida "Diqqat" ham tanlanadi) |
| Diqqat | Tovar harakatiga hujjat topilmadi yoki mos emas; taqiqlangan zona; shu paytda smenada hech kim qayd etilmagan; kamera ro'yxatda yo'q |
| Ma'lumot | Ish vaqtidagi oddiy harakat. Jurnalda qoladi, signal bermaydi |

## Face ID (ixtiyoriy)

```bash
pip install -r requirements-faceid.txt
```

```bash
python -m app.cli faceid-models
```

```bash
python -m app.cli genkey
```

Chiqqan `BIOMETRIC_KEY=...` qatorini `backend/.env`ga qo'ying va serverni qayta ishga tushiring. Bu kalitni alohida joyda ham saqlang.

1. Xodimdan **yozma rozilik** oling. Xodim sahifasida hujjat raqamini kiriting.
2. *Ro'yxatga olish*. Uchta kadr olinadi, 128 ta songa aylantiriladi va o'chiriladi.
3. *Face ID terminal* sahifasini kirishdagi planshet yoki kompyuterda oching (HTTPS shart).

**Chegarasi:** tiriklik bitta oddiy kameradan passiv baholanadi. Qog'oz va telefon ekranini ushlaydi, lekin sertifikatlangan himoya (ISO 30107-3) emas va niqob yoki sifatli hujumga qarshi kafolat bermaydi. Terminal ko'z oldida tursin. Kamera juda yaqin turgan odamni ham rad etishi mumkin: yuz oval ichiga sig'sin. Shu sababli Face ID orqali kelgan har yozuv **menejer tasdig'ini kutadi** va tasdiqlanmaguncha ish haqiga kirmaydi.

## Eski shartnoma

`POST /event` (`kamera`, `matn`, `rasm`, sarlavha `X-API-Key`) o'zgarmagan. Bu arxivdagi bot to'rt fayldan iborat edi: `bot.py`, `kamera.py`, `requirements.txt`, `.env.example`. `baza.py`, `voqealar.py` va `/holat` manzili unda **yo'q**. Kamera holati saytning `/api/v1/ingest/heartbeat` manziliga boradi.

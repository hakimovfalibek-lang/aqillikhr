# API ma'lumotnomasi

Koddan avtomatik yaratilgan (`python tools/hujjat.py`). Jami 153 ta amal. Prefiks: `/api/v1` (`/api/health` bundan mustasno).
Server `ENVIRONMENT=development` bo'lganda interaktiv hujjat: `/api/docs`. Productionda u o'chiq.

- **Sayt:** `aq_session` HttpOnly cookie. O'zgartiruvchi so'rovlarda `X-CSRF-Token` (qiymati `/auth/me` javobida).
- **Qurilmalar:** `X-API-Key`. `ingest` kaliti faqat hodisa yuboradi, `bot` kaliti faqat bot navbati bilan ishlaydi.
- **Xato shakli:** `{"error": {"code": "...", "message": "o'zbekcha matn", "fields": {"maydon": "sabab"}}}`
- Boshqa tashkilot yozuvi doim `404` qaytaradi. Hodisa holatini o'zgartirishda `version` yuboriladi, eskirgan bo'lsa `409 stale`.
- **Holat kodlari:** `401` kirilmagan, `403` ruxsat yo'q yoki CSRF, `404` yo'q yoki begona, `409` holat to'qnashuvi, `413` katta fayl, `415` fayl turi, `422` maydon xatosi, `429` ko'p urinish, `503` baza javob bermayapti (`Retry-After` bilan).
- **Takrorlash:** `GET` ni xavfsiz qayta yuborish mumkin. Qurilma hodisasini ham: `Idempotency-Key` bir xil bo'lsa bitta yozuv qoladi. Boshqa yozish so'rovlarini avtomatik takrorlamang.
- To'liq sxema: [openapi.json](openapi.json). v1.0 bilan moslik `backend/tests/test_contract.py`da tekshiriladi: 92 ta eski amal saqlangan.


## Autentifikatsiya

| Usul | Yo'l | Ruxsat | Izoh |
|---|---|---|---|
| POST | `/auth/login` | ochiq | Kirish. 5 ta xato urinishdan keyin 15 daqiqa bloklanadi |
| GET | `/auth/me` | kirgan foydalanuvchi | Foydalanuvchi, rol, ruxsatlar, CSRF tokeni |
| POST | `/auth/logout` | kirgan foydalanuvchi |  |
| POST | `/auth/password` | kirgan foydalanuvchi | Parolni almashtirish, qolgan sessiyalar yopiladi |
| PUT | `/auth/preferences` | kirgan foydalanuvchi | Shaxsiy til: sayt, hisobot fayllari va Telegram xabarlari shu tilda |
| POST | `/auth/switch-org` | kirgan foydalanuvchi | Boshqa tashkilotga o'tish (a'zo bo'lsa) |

## Video arxiv

| Usul | Yo'l | Ruxsat | Izoh |
|---|---|---|---|
| GET | `/archive/range` | `events.view` + `evidence.view` | Oraliqda nechta fayl bor va hajmi qancha |
| GET | `/archive/range/download` | `events.view` + `evidence.view` | Vaqt oralig‘idagi hamma rasm va kliplar, ZIP |
| GET | `/archive/{vid}/download` | `events.view` + `evidence.view` | Bitta rasm yoki klipni yuklab olish |
| GET | `/archive/events/{eid}/download` | `events.view` + `evidence.view` | Hodisaning klipi (bo‘lmasa rasmi). Demo hodisada demo videodan kesib olinadi |
| GET | `/archive` | `events.view` + `evidence.view` | Dalili bor hodisalar |

## Jonli monitoring

| Usul | Yo'l | Ruxsat | Izoh |
|---|---|---|---|
| GET | `/monitoring` | `cameras.view` + `events.view` | Signallar, bugungi ko'rsatkichlar, AI holati |

## Bildirishnomalar

| Usul | Yo'l | Ruxsat | Izoh |
|---|---|---|---|
| GET | `/alerts` | kirgan foydalanuvchi | Bildirishnomalar: kind, severity, unread |
| POST | `/alerts/read` | kirgan foydalanuvchi | O'qilgan deb belgilash (faqat o'ziga) |

## 1C solishtirish

| Usul | Yo'l | Ruxsat | Izoh |
|---|---|---|---|
| GET | `/reconciliation` | `events.view` + `documents.view` | Kuzatilgan harakat va hujjat yonma-yon |

## Tashkilot

| Usul | Yo'l | Ruxsat | Izoh |
|---|---|---|---|
| GET | `/warehouses/overview` | `documents.view` | Omborlar holati |
| GET | `/organization` | kirgan foydalanuvchi |  |
| PUT | `/organization` | `org.manage` |  |
| GET | `/warehouses` | kirgan foydalanuvchi |  |
| POST | `/warehouses` | `org.manage` |  |
| PUT | `/warehouses/{wid}` | `org.manage` |  |
| GET | `/shifts` | kirgan foydalanuvchi |  |
| POST | `/shifts` | `employees.manage` |  |
| PUT | `/shifts/{sid}` | `employees.manage` |  |
| GET | `/users` | `users.manage` |  |
| POST | `/users` | `users.manage` | Vaqtinchalik parol bir marta qaytadi |
| GET | `/users/assignable` | `events.review` | Mas'ul qilib belgilash mumkin bo'lganlar |
| PATCH | `/users/{uid}` | `users.manage` |  |
| POST | `/users/{uid}/reset-password` | `users.manage` |  |
| GET | `/audit-logs` | `audit.view` | Audit jurnali |

## Hisobotlar

| Usul | Yo'l | Ruxsat | Izoh |
|---|---|---|---|
| GET | `/reports/events.xlsx` | `events.view` | `scope=incidents` bo'lsa faqat tekshiruv talab qilganlari |
| GET | `/reports/reconciliation.xlsx` | `events.view` + `documents.view` |  |

## Boshqaruv paneli

| Usul | Yo'l | Ruxsat | Izoh |
|---|---|---|---|
| GET | `/dashboard` | `dashboard.view` | Ko'rsatkichlar. Bo'limlar rolga qarab qaytadi |

## Kameralar

| Usul | Yo'l | Ruxsat | Izoh |
|---|---|---|---|
| GET | `/cameras` | `cameras.view` |  |
| POST | `/cameras` | `cameras.manage` |  |
| PUT | `/cameras/{cid}` | `cameras.manage` |  |
| DELETE | `/cameras/{cid}` | `cameras.manage` |  |
| GET | `/cameras/{cid}/snapshot` | `evidence.view` | Oxirgi kadr |
| GET | `/cameras/{cid}/stream` | `evidence.view` | Jonli oqim: kadr va qutilar bitta paketda |
| POST | `/cameras/{cid}/zones` | `cameras.manage` | Zona qo'shish: ko'pburchak 0..1 ulushda |
| PUT | `/cameras/{cid}/zones/{zid}` | `cameras.manage` |  |
| DELETE | `/cameras/{cid}/zones/{zid}` | `cameras.manage` |  |

## Qurilmalar (kamera va bot)

| Usul | Yo'l | Ruxsat | Izoh |
|---|---|---|---|
| POST | `/ingest/events` | kalit: `ingest` | Hodisani qabul qilish (idempotent) |
| POST | `/ingest/events/{event_id}/video` | kalit: `ingest` | Hodisaga keyinroq tayyor bo‘lgan klipni biriktirish |
| POST | `/ingest/heartbeat` | kalit: `ingest` | Kameraning haqiqiy holati |
| GET | `/ingest/config` | kalit: `ingest` | Kamera dasturi uchun sozlama: zonalar, sinflar, ishonch chegarasi |
| POST | `/ingest/live` | kalit: `ingest` | Jonli holat va (kimdir ko‘rayotgan bo‘lsa) kadr |

## Hodisalar

| Usul | Yo'l | Ruxsat | Izoh |
|---|---|---|---|
| GET | `/events` | `events.view` | Filtrlar: status, severity, recon, camera_id, warehouse_id, date_from, date_to, q, page |
| GET | `/events/{eid}` | `events.view` |  |
| POST | `/events/{eid}/status` | `events.review` | Holatni o'zgartirish, `version` majburiy |
| POST | `/events/{eid}/notes` | `events.review` |  |
| POST | `/events/{eid}/assign` | `events.review` |  |
| POST | `/events/{eid}/recheck` | `events.review` + `documents.view` | Hujjatlar bilan qayta solishtirish |
| POST | `/events/{eid}/document` | `events.review` + `documents.view` | Hujjatni qo'lda biriktirish yoki uzish |
| GET | `/events/{eid}/evidence/{vid}` | `evidence.view` | Rasm yoki klip. Ochilgani auditga yoziladi |

## Xodimlar

| Usul | Yo'l | Ruxsat | Izoh |
|---|---|---|---|
| GET | `/employees` | `employees.view` |  |
| POST | `/employees` | `employees.manage` |  |
| PUT | `/employees/{eid}` | `employees.manage` |  |
| GET | `/employees/{eid}` | `employees.view` |  |
| GET | `/employees/{eid}/calendar` | `employees.view` + `attendance.view` | Oylik davomat kalendari va kunbay hisob |
| POST | `/employees/{eid}/rates` | `employees.manage` + `salary.view` | Yangi soatlik stavka (sanadan boshlab) |

## Davomat

| Usul | Yo'l | Ruxsat | Izoh |
|---|---|---|---|
| GET | `/attendance` | `attendance.view` |  |
| POST | `/attendance` | `attendance.manage` | O'tgan kunni sabab bilan kiritish |
| GET | `/attendance/board` | `attendance.view` | Bugungi holat |
| POST | `/attendance/clock` | `attendance.manage` | Hozir kirish yoki chiqishni qo'lda qayd etish |
| PUT | `/attendance/{aid}` | `attendance.manage` | Tuzatish. Eski qiymat tarixda qoladi |
| POST | `/attendance/{aid}/verify` | `attendance.manage` | Tasdiqlash yoki rad etish |
| POST | `/attendance/verify-many` | `attendance.manage` | Bir nechta yozuvni birga tasdiqlash |
| GET | `/attendance/{aid}/corrections` | `attendance.view` |  |
| GET | `/attendance/export.xlsx` | `attendance.view` |  |

## Face ID

| Usul | Yo'l | Ruxsat | Izoh |
|---|---|---|---|
| GET | `/face/status` | kirgan foydalanuvchi | Modul tayyormi, tiriklik modeli bormi |
| POST | `/face/consent/{eid}` | `biometrics.manage` |  |
| DELETE | `/face/consent/{eid}` | `biometrics.manage` |  |
| POST | `/face/enroll/{eid}` | `biometrics.manage` | Yuzni ro'yxatga olish. Rasm saqlanmaydi |
| POST | `/face/check` | `faceid.operate` | Tiriklik, tanish, davomat |
| GET | `/face/attempts` | `attendance.view` |  |

## Ombor hujjatlari

| Usul | Yo'l | Ruxsat | Izoh |
|---|---|---|---|
| GET | `/documents` | `documents.view` |  |
| POST | `/documents` | `documents.manage` |  |
| GET | `/documents/imports` | `documents.view` |  |
| POST | `/documents/import` | `documents.manage` | CSV/XLSX. `dry_run=true` bo'lsa faqat tekshiradi |
| GET | `/documents/{did}` | `documents.view` |  |
| POST | `/documents/{did}/status` | `documents.manage` |  |

## Ish haqi

| Usul | Yo'l | Ruxsat | Izoh |
|---|---|---|---|
| GET | `/payroll/periods` | `payroll.view` |  |
| POST | `/payroll/periods` | `payroll.manage` | Davr yaratish va hisoblash |
| GET | `/payroll/periods/{pid}` | `payroll.view` |  |
| DELETE | `/payroll/periods/{pid}` | `payroll.manage` |  |
| POST | `/payroll/periods/{pid}/recalculate` | `payroll.manage` | Qayta hisoblash (qoralama bo'lsa) |
| POST | `/payroll/periods/{pid}/adjustments` | `payroll.manage` |  |
| DELETE | `/payroll/periods/{pid}/adjustments/{aid}` | `payroll.manage` |  |
| POST | `/payroll/periods/{pid}/finalize` | `payroll.manage` | Yakunlash. Keyin o'zgarmaydi. To'lov bajarilmaydi |
| GET | `/payroll/periods/{pid}/export.{ext}` | `payroll.view` |  |

## Moliyaviy tahlil (demo)

| Usul | Yo'l | Ruxsat | Izoh |
|---|---|---|---|
| GET | `/finance/units` | `employees.view` | Sexlar va omborlar (hisobot birliklari) |
| POST | `/finance/units` | `finance.manage` | Sex qo‘shish |
| PUT | `/finance/units/{uid}` | `finance.manage` | Sex nomini yoki holatini o‘zgartirish |
| GET | `/finance/overview` | `finance.view` | Tashkilot, sex yoki ombor bo‘yicha moliyaviy ko‘rinish |
| GET | `/finance/profitability` | `finance.view` | Sex va omborlar natijasi, davrlar taqqoslanadi |
| GET | `/finance/entries` | `finance.view` | Daromad va xarajat yozuvlari |
| POST | `/finance/entries` | `finance.manage` | Namunaviy yozuv qo‘shish |
| GET | `/finance/entries/{fid}` | `finance.view` | Yozuv, uning asosi va tarixi |
| PUT | `/finance/entries/{fid}` | `finance.manage` | Qoralamani tahrirlash |
| DELETE | `/finance/entries/{fid}` | `finance.manage` | Qoralamani o‘chirish (tasdiqlangan yozuv o‘chirilmaydi) |
| POST | `/finance/entries/{fid}/action` | `finance.manage` | Yuborish, tasdiqlash, rad etish yoki storno |
| GET | `/finance/incidents/{eid}` | `events.view` + `finance.propose` | Hodisaning ehtimoliy moliyaviy ta’siri |
| PUT | `/finance/incidents/{eid}/exposure` | `events.review` + `finance.propose` | Ehtimoliy xavfni baholash (xarajat emas) |
| DELETE | `/finance/incidents/{eid}/exposure` | `events.review` + `finance.propose` | Bahoni bekor qilish |
| POST | `/finance/incidents/{eid}/proposal` | `events.review` + `finance.propose` | Moliyaviy tuzatish taklifi (tasdiqlanmaguncha hisobga kirmaydi) |
| GET | `/finance/export/entries.xlsx` | `finance.view` | Yozuvlar, Excel |
| GET | `/finance/export/profitability.xlsx` | `finance.view` | Bo‘linmalar natijasi, Excel |

## AI hisobotlar

| Usul | Yo'l | Ruxsat | Izoh |
|---|---|---|---|
| GET | `/reports` | `reports.view` | Hisobotlar tarixi |
| POST | `/reports` | `reports.manage` | Hisobotni hozir tuzish |
| GET | `/reports/summary` | `reports.view` | Oxirgi hisobotlar va keyingi avtomatik ishga tushish |
| POST | `/reports/telegram/link-code` | `reports.view` | Hisobotlarni Telegramda olish uchun shaxsiy kod |
| GET | `/reports/settings` | `reports.manage` | Jadval, kritik qoidalar, qabul qiluvchilar va AI holati |
| PUT | `/reports/schedules` | `reports.manage` |  |
| PUT | `/reports/rules` | `reports.manage` |  |
| PUT | `/reports/people/{uid}` | `reports.manage` + `users.manage` | Kim nimani oladi |
| POST | `/reports/demo/critical` | `reports.manage` | Demo: kritik signal simulyatsiyasi |
| GET | `/reports/{rid}` | `reports.view` |  |
| GET | `/reports/{rid}/telegram` | `reports.view` | Telegram xabarining ko‘rinishi (joriy foydalanuvchi yoki tanlangan rol uchun) |
| GET | `/reports/{rid}/pdf` | `reports.view` | PDF, joriy ruxsatga ko‘ra |
| GET | `/reports/{rid}/xlsx` | `reports.view` | Excel, joriy ruxsatga ko‘ra |
| POST | `/reports/{rid}/regenerate` | `reports.manage` | Shu davrni qayta hisoblash. Eski nusxa o‘zgarmaydi, yangisi yaratiladi |
| POST | `/reports/{rid}/deliveries/{did}/retry` | `reports.manage` | Bitta kanalni qayta yuborish |

## Telegram bot xizmati

| Usul | Yo'l | Ruxsat | Izoh |
|---|---|---|---|
| POST | `/bot/heartbeat` | kalit: `bot` | Bot tirik. Ruxsat etilgan chatlar qaytadi |
| POST | `/bot/link` | kalit: `bot` |  |
| POST | `/bot/legacy-chats` | kalit: `bot` |  |
| POST | `/bot/unsubscribe` | kalit: `bot` |  |
| POST | `/bot/notifications/lease` | kalit: `bot` | Navbatdagi xabarlarni olish |
| POST | `/bot/notifications/{nid}/result` | kalit: `bot` |  |
| GET | `/bot/notifications/{nid}/pdf` | kalit: `bot` | Hisobotning PDF nusxasi, faqat shu xabar egasining roliga ko‘ra |
| GET | `/bot/notifications/{nid}/xlsx` | kalit: `bot` | Hisobotning Excel nusxasi, faqat shu xabar egasining roliga ko‘ra |
| GET | `/bot/events/{eid}/video` | kalit: `bot` | Hodisa klipi. Telegram uchun MP4 (WebM bo‘lsa o‘tkaziladi) |
| GET | `/bot/events/{eid}/image` | kalit: `bot` |  |
| GET | `/bot/report` | kalit: `bot` |  |
| POST | `/bot/action` | kalit: `bot` |  |

## Integratsiyalar

| Usul | Yo'l | Ruxsat | Izoh |
|---|---|---|---|
| GET | `/integrations` | `integrations.view` |  |
| POST | `/integrations/keys` | `integrations.manage` | Kalit faqat shu javobda to'liq ko'rinadi |
| DELETE | `/integrations/keys/{kid}` | `integrations.manage` |  |
| POST | `/integrations/telegram/link-code` | `events.view` | 15 daqiqalik bir martalik kod |
| PATCH | `/integrations/telegram/recipients/{rid}` | `events.view` |  |
| POST | `/integrations/telegram/test` | `events.view` |  |
| GET | `/integrations/telegram/notifications` | `integrations.view` |  |
| POST | `/integrations/telegram/notifications/{nid}/retry` | `integrations.manage` |  |
| POST | `/integrations/onec/check` | `integrations.manage` | 1C ga haqiqiy ulanish sinovi |
| POST | `/integrations/onec/sync` | `integrations.manage` | 1C hujjatlarini olish |

## Demo

| Usul | Yo'l | Ruxsat | Izoh |
|---|---|---|---|
| POST | `/demo/event` | `events.review` | Demo hodisa ssenariysi |
| GET | `/demo/cameras/{cid}/cues` | `evidence.view` | Demo videodagi haqiqiy aniqlashlar (joriy zonalar bo‘yicha) |
| POST | `/demo/cue` | `evidence.view` + `events.view` | Video aniqlash lahzasiga yetdi: hodisa yoziladi |
| GET | `/demo/media/{key}/{name}` | `evidence.view` | Demo video, uning qutilari va kadrlari |
| POST | `/demo/finance` | `finance.manage` | Simulyatsiya: tasdiqlangan daromad yoki xarajat |
| POST | `/demo/reset` | `org.manage` | Demo ma’lumotlarni boshlang‘ich holatga qaytarish |
| POST | `/demo/face` | `faceid.operate` |  |

## Tizim

| Usul | Yo'l | Ruxsat | Izoh |
|---|---|---|---|
| GET | `/api/health` | ochiq | Server va baza ishlayotganini tekshirish |

## Rollar va ruxsatlar

| Ruxsat | Egasi | Direktor | Menejer | HR menejer | Hisobchi | Kuzatuvchi |
|---|---|---|---|---|---|---|
| `attendance.manage` | ✓ | ✓ | ✓ | ✓ |  |  |
| `attendance.view` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `audit.view` | ✓ | ✓ |  |  |  |  |
| `biometrics.manage` | ✓ | ✓ |  | ✓ |  |  |
| `cameras.manage` | ✓ | ✓ | ✓ |  |  |  |
| `cameras.view` | ✓ | ✓ | ✓ |  |  | ✓ |
| `dashboard.view` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `documents.manage` | ✓ | ✓ | ✓ |  | ✓ |  |
| `documents.view` | ✓ | ✓ | ✓ |  | ✓ | ✓ |
| `employees.manage` | ✓ | ✓ |  | ✓ |  |  |
| `employees.view` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `events.review` | ✓ | ✓ | ✓ |  |  |  |
| `events.view` | ✓ | ✓ | ✓ |  |  | ✓ |
| `evidence.view` | ✓ | ✓ | ✓ |  |  |  |
| `faceid.operate` | ✓ | ✓ | ✓ | ✓ |  |  |
| `finance.manage` | ✓ | ✓ |  |  | ✓ |  |
| `finance.propose` | ✓ | ✓ | ✓ |  |  |  |
| `finance.view` | ✓ | ✓ |  |  | ✓ |  |
| `integrations.manage` | ✓ | ✓ |  |  |  |  |
| `integrations.view` | ✓ | ✓ | ✓ |  |  |  |
| `org.manage` | ✓ | ✓ |  |  |  |  |
| `payroll.manage` | ✓ | ✓ |  |  | ✓ |  |
| `payroll.view` | ✓ | ✓ |  |  | ✓ |  |
| `reports.manage` | ✓ | ✓ |  |  |  |  |
| `reports.view` | ✓ | ✓ | ✓ | ✓ | ✓ |  |
| `salary.view` | ✓ | ✓ |  | ✓ | ✓ |  |
| `users.manage` | ✓ | ✓ |  |  |  |  |

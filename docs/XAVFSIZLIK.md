# Xavfsizlik ko'rigi

O'z kodimiz bo'yicha ichki ko'rik va avtomatik testlar natijasi. Mustaqil penetratsion test **o'tkazilmagan**.

## Nima himoyalangan

| Mavzu | Qanday |
|---|---|
| Kirish | Argon2 parol, 5 ta xato urinishdan keyin 15 daqiqa blok (parallel urinishda ham), email mavjudligi oshkor qilinmaydi, vaqtinchalik parol birinchi kirishda almashtiriladi |
| Sessiya | Bazada, tokenning faqat xeshi. HttpOnly, SameSite=Lax, productionda Secure cookie. 2 soat harakatsizlik yoki 12 soatdan keyin tugaydi. Parol, rol yoki holat o'zgarsa sessiyalar yopiladi |
| CSRF | Har o'zgartiruvchi so'rovda alohida token |
| Rollar | Har amalda serverda tekshiriladi. Brauzer yuborgan rolga ishonilmaydi |
| Tashkilotlar ajratilgani | Har so'rov `org_id` bilan. Begona yozuv `404` qaytaradi. Hamma modulda begona tashkilot bilan sinalgan |
| Kalitlar | Faqat xeshi saqlanadi, bir marta ko'rsatiladi, alohida bekor qilinadi. Kamera kaliti ma'lumot o'qiy olmaydi |
| Bot tokeni | Faqat bot kompyuterining `.env` faylida. Saytga ham, brauzerga ham bormaydi |
| Hajm | Har so'rov 57 MB gacha, uzunligi aytilmagan oqim ham sanaladi |
| Fayllar | Mazmuni bo'yicha tekshiriladi (faqat JPEG/PNG/WEBP, MP4/WebM), hajm cheklangan, tasodifiy nom, veb-papkadan tashqarida, faqat ruxsatli foydalanuvchiga. Har ochilgani auditga yoziladi |
| Import | Hajm va qator chegarasi. Eksportda `=`, `+`, `-`, `@` bilan boshlangan matn formulaga aylanmaydi |
| Biometrika | Rasm saqlanmaydi. 128 sonli vektor Fernet bilan shifrlangan. Rozilik yozuvisiz ro'yxatga olinmaydi. Rozilik bekor bo'lsa yoki xodim ketsa darhol o'chadi |
| Audit | Bazadagi trigger yozuvni o'zgartirish va o'chirishni taqiqlaydi. Baza egasi (`aqillik` roli) `TRUNCATE` qila oladi, shuning uchun bu kafolat ilova darajasida, baza administratoridan himoya emas |
| Kamera | RTSP login va paroli faqat kamera kompyuterida. Saytga manzilning login-parolsiz qismi keladi. Jonli oqim faqat dalilni ko'rish ruxsati bilan |
| Moliya (demo) | Faqat demo tashkilotda, server tekshiradi. Tasdiqlash huquqi egada, direktorda, hisobchida. Menejer faqat o'z hodisasi bo'yicha taklif yuboradi. Tasdiqlangan yozuv o'chmaydi, storno qilinadi |
| AI hisobotlar | Har kanal bitta rol filtridan o'tadi: ko'rish mumkin bo'lmagan bo'lim faylga yozilmaydi. Ruxsat Telegramga yuborish paytida yana tekshiriladi. Ochiq havola yo'q, har yuklash auditda. Tashqi AI ga faqat rozilik bilan yig'ma raqam boradi |
| Xatolar | Baza uzilsa `503`, javobda va jurnalda ulanish satri yo'q |
| Brauzer | CSP (`script-src 'self'`), `X-Frame-Options: DENY`, `nosniff`, HSTS (productionda) |
| Pul | `numeric`/`Decimal`. To'lov funksiyasi yo'q |

## Tekshiruvlar

| Vosita | Natija |
|---|---|
| Xavfsizlik testlari | [TEST.md](TEST.md), `test_auth_security.py` |
| `npm audit` | 0 ta zaiflik |
| `pip-audit` | 1 ta: Pillow 13.0.0, CVE-2026-137940. Tuzatilgan versiya hali chiqmagan. Faqat `ImageMath` bo'lish amaliga tegishli, u **ishlatilmaydi**. Qo'shimcha chora: TIFF dekoderi yopilgan |
| `bandit` (o'rta va yuqori) | 1 ta o'rta: `urllib` bilan yuklash. Manzil kodda doimiy HTTPS, fayl SHA-256 bilan tekshiriladi |

### 3.0 da qo'shilganlar

- **Yuklab olish.** Faqat sessiya va *dalil ko'rish* ruxsati bilan. Fayl nomi server tomonidan tuziladi, begona tashkilot `404` oladi. Kim, qachon, qaysi faylni olgani har safar auditga yoziladi. Bir martada ko'pi bilan 500 fayl, 2 GB, 31 kun.
- **Telegram sozlamasi.** Har kim faqat o'z obunasini o'zgartiradi, to'xtatish boshqaruvchida. Bot tokeni avvalgidek faqat bot kompyuterida, brauzerga chiqmaydi.
- **Tugma.** Bitta bosish buzilishni tasdiqlamaydi: avval "Ko'rildi", keyin "Tasdiqlash". Eski xabardagi tugma yangi qarorni bekor qila olmaydi.
- **Ish haqi.** Kunlar hammaga ko'rinadi, summa faqat ish haqi ruxsati borlarga: menejer javobida summa maydonlari umuman yo'q.

## Qolgan xavflar

1. **Ikki bosqichli kirish (2FA) yo'q.** Direktor va ega hisobi uchun keyingi navbatda tavsiya qilinadi.
2. **Tiriklik tekshiruvi passiv**, sertifikatlanmagan. Yolg'iz himoya deb qaralmasin.
3. **Dalil fayllari diskda shifrlanmagan.** Server diskini shifrlang (LUKS, BitLocker).
4. Kalitlar bo'yicha so'rov chegarasi har server jarayonida alohida hisoblanadi. Login chegarasi bazada, umumiy.
5. "Parolni unutdim" xati yo'q: parolni direktor yoki ega tiklaydi.
6. Uslublar uchun CSP'da `unsafe-inline` bor (skriptlar uchun emas).
7. `KIRISH_KODI`ni terish urinishlari cheklanmagan: uzun kod qo'ying yoki faqat bir martalik kodlardan foydalaning.
8. 8000-portni to'g'ridan-to'g'ri tashqariga ochmang, faqat Caddy orqali.
9. "Yangi" holatida qolgan hodisaning rasmi ham saqlash muddati tugagach o'chadi. Muhim hodisani tekshiruvga oling.
10. Moliyaviy yozuvni kiritgan odam uni o'zi tasdiqlay oladi (demo uchun). Haqiqiy buxgalteriyaga ulashdan oldin ikki kishilik tasdiq kerak.
11. Hisobot nusxalari muddatsiz saqlanadi va ichida xodim ismi, ish haqi bor. Saytda ruxsat bilan yopiq, lekin baza va zaxira faylini siz himoyalaysiz.
12. Bot kamerani faqat o'z kompyuteridan qabul qiladi (`127.0.0.1:8080`, avvalgidek). Kamera boshqa kompyuterda bo'lsa, hodisa bot orqali emas, to'g'ridan-to'g'ri saytga boradi.

## Litsenziyalar

| Qism | Litsenziya | Tijoratda |
|---|---|---|
| Aniqlash modeli YOLOX-Tiny, kodi va vazni | Apache-2.0 | Mumkin, yopiq kodli xizmatda ham. `bot/modellar/LICENSE` fayli birga tarqatilsin |
| ONNX Runtime, OpenCV | MIT, Apache-2.0 | Mumkin |
| Demo videolar | CC BY 4.0 (Intel IoT DevKit, sample-videos) | Manba ko'rsatilsa mumkin. Kirish sahifasida ko'rsatilgan |
| Qolgan kutubxonalar | MIT, BSD, Apache 2.0, PostgreSQL, LGPL (psycopg) | Mumkin. Hamma o'rnatiladigan paket tekshirildi: AGPL va GPL yo'q |

2.1 gacha ishlatilgan Ultralytics YOLOv8 (AGPL-3.0) 2.2 da butunlay olib tashlandi. Eski arxivni mijozga bermang. Model ommaviy COCO suratlarida o'rgatilgan, bu sohada odatiy amaliyot. Yakuniy huquqiy xulosani yuristingiz beradi.

## Siz bajarishingiz kerak

- [ ] `ENVIRONMENT=production`, `ALLOWED_HOSTS` va HTTPS qo'yilgan
- [ ] Baza paroli kuchli, 5432 va 8000-portlar tashqariga yopiq
- [ ] Bot tokeni ilgari brauzerga kiritilgan bo'lsa, BotFather'da `/revoke` qilib yangilangan. **Eski prototip tokenni brauzerdan yuborgan**
- [ ] `BIOMETRIC_KEY` alohida joyda saqlangan
- [ ] Zaxira boshqa qurilmaga ham ko'chiriladi va tiklash sinab ko'rilgan
- [ ] Videokuzatuv va biometrika bo'yicha xodimlar ogohlantirilgan, yozma rozilik olingan. Shaxsiy ma'lumotlar qonuni talablari (ma'lumotni O'zbekistonda saqlash, bazani ro'yxatdan o'tkazish) yurist bilan tekshirilgan

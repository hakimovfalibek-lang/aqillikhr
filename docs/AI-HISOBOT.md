# AI biznes hisobotlari

Agent hisobotni hech kim so'ramasdan o'zi tuzadi: raqamlarni bazadan hisoblaydi, tekshiradi, izoh yozadi va to'rt kanalga chiqaradi: sayt, Telegram, PDF, Excel.

Saytda: **Kuzatuv → AI hisobotlar**.

## Nima, qachon

Vaqt Toshkent bo'yicha. Hammasini **Jadval va ruxsatlar** bo'limida o'zgartirish mumkin.

| Hisobot | Standart vaqt | Davr | Taqqoslash |
|---|---|---|---|
| Kunlik | Har kuni 20:00 | Bugun shu paytgacha | Kechagi kunning shu soatigacha |
| Haftalik | Dushanba 09:00 | Oxirgi 7 to'liq kun | Undan oldingi 7 kun |
| Oylik | Oyning 1-kuni 09:00 | O'tgan to'liq oy | Undan oldingi oy |
| Kritik | Hodisa bo'lgan zahoti | Hodisa | Oxirgi 7 kun va undan oldingi 7 kun |
| Moliyaviy, ombor, xodimlar | Qo'lda | Tanlangan oraliq | Xuddi shuncha oldingi davr |

Kunlik vaqti tushdan oldinga qo'yilsa, hisobot kechagi to'liq kun uchun tuziladi.

## Kritik ogohlantirish

| Qoida | Standart |
|---|---|
| Taqiqlangan zona buzildi | Yoqilgan |
| Yuqori ustuvorlikdagi boshqa hodisa | Yoqilgan |
| Kamera bilan aloqa uzildi | Yoqilgan |
| Xavfsizlik hodisasi takrorlandi | Bir soatda bitta kamerada 3 marta |
| Hujjatdan katta farq | 3 birlikdan boshlab |
| Takror oralig'i | 30 daqiqa |

Bitta kamera va sabab uchun takror oralig'ida bitta hisobot chiqadi. Keyingilari shu hisobotga "takror signal" bo'lib qo'shiladi. Hodisaning o'z Telegram xabari bo'lsa, hisobot uchun ikkinchi xabar yuborilmaydi: holati o'sha xabardan olinadi. Uzilishdan keyin bir soatdan kech kelgan eski hodisalar ogohlantirish bermaydi, lekin saytda turadi.

## Raqamlar qayerdan

```
bazadagi yozuvlar → aniq yig'indi → ikkinchi yo'l bilan qayta sanash → izoh → matndagi raqamlar tekshiruvi → o'zgarmas nusxa
                                                                                                                    │
                                                                             sayt · Telegram · PDF · Excel ◄── rolga ko'ra ko'rinish
```

- Hamma sonni server hisoblaydi. AI modeli hech qachon raqam yozmaydi va bazani ko'rmaydi.
- Asosiy yig'indilar SQL bilan boshqa yo'ldan qayta sanaladi. Bittasi ham mos kelmasa, hisobot **chiqmaydi**, xatosi ko'rinadi.
- Tayyor nusxani bazadagi trigger o'zgartirishga qo'ymaydi. To'rt kanal shu bitta nusxadan chiqadi.
- **Qayta tuzish** eski nusxani saqlab, yangisini yaratadi.
- Hodisaning holati ("ochiq", "ko'rib chiqilgan") hisobot davri oxiridagi holat bo'yicha sanaladi, bugungi emas.
- Oldingi davr yozuvlari to'liq bo'lmasa, tendensiya aytilmaydi va sababi "Manba va cheklovlar"da yoziladi. Juda kichik sondan (5 dan kam) foiz chiqarilmaydi.
- Har kuzatuv ostida: hozirgi va oldingi qiymat, farq, davr, manba hodisalar.

Kameralar holati, ehtimoliy xavf va tasdiq kutayotgan yozuvlar hisobot tuzilgan paytdagi holat. Hisobotda shunday yoziladi.

## Izohni kim yozadi

**Standart: server qoidalari.** Kalit va internet kerak emas. Hisobotda "xulosa qoidalar asosida tuzilgan, AI modeli ulanmagan" deb yoziladi, demoda `DEMO` belgisi bilan.

**Ixtiyoriy: Claude modeli.**

```bash
pip install -r requirements-ai.txt
```

`backend/.env`:

```
AI_PROVIDER=anthropic
AI_API_KEY=...
```

Server qayta yoqilgach, direktor saytda **Jadval va ruxsatlar → Izohni kim yozadi** bo'limida rozilik beradi. Rozilik bo'lmasa hech narsa yuborilmaydi.

| Modelga boradi | Bormaydi |
|---|---|
| Bitta bo'limning yig'ma ko'rsatkichlari va oldingi davr qiymati | Xodim ismi, telefon, email |
| Kamera va bo'linma nomi | Rasm, video, yuz ma'lumoti |
| Davr va ma'lumot kamchiliklari | Kalit, parol, baza ulanishi |

Model raqam o'rniga `{zone}` kabi belgi qo'yadi, qiymatni server yozadi. Matn quyidagilardan birini buzsa rad etiladi, bir marta qayta so'raladi, keyin qoida matni qo'yiladi:

- raqam yoki son so'zi to'g'ridan-to'g'ri yozilgan, noma'lum ko'rsatkich
- "ko'paydi", "kamaydi" haqiqiy farqqa mos emas
- o'g'irlik, ayb, jazo, ishdan bo'shatish, aniqlik foizi haqidagi gap
- ehtimoliy xavf xarajat deb yozilgan

Model javob bermasa hisobot baribir o'z vaqtida chiqadi. Standart model (`AI_MODEL`) so'rovlarni 30 kun saqlashni talab qiladi: shartnomangizda ma'lumot saqlamaslik sharti bo'lsa, boshqa model tanlang.

## Kim nimani oladi

| Rol | Hisobot tarkibi |
|---|---|
| Ega, direktor | Hammasi |
| Menejer | Kuzatuv, ombor hujjatlari, davomat. Bo'linma biriktirilsa, faqat o'shaniki. Moliya va ish haqi **yo'q** |
| HR menejer | Faqat xodimlar va davomat |
| Hisobchi | Moliya va ish haqi |
| Kuzatuvchi | Hisobot olmaydi. Direktor alohida ochsa, faqat operatsion qism |

- Ruxsat sayt, Telegram, PDF va Excel uchun bitta joyda, serverda tekshiriladi. Ko'rish mumkin bo'lmagan bo'lim faylga umuman yozilmaydi.
- Telegram navbatida turgan xabar yuborilish oldidan yana tekshiriladi. Rol o'zgarsa matn o'zgaradi, ruxsat olinsa xabar bekor bo'ladi.
- Ochiq doimiy havola yo'q. Telegramdagi havola saytga kirishni talab qiladi.
- Telegram xabari: qisqa xulosa, asosiy ko'rsatkichlar, muammolar, tavsiyalar va PDF ilova, menejer tilida. Jadvalda "Excel nusxasi ham yuborilsin" yoqilsa, Excel alohida xabar bo'lib, hisobotga javob tarzida keladi.
- Har kim *Telegram xabarlari → Sozlash*da avtomatik hisobotni o'zi o'chirib qo'yishi mumkin. Tinch soatlarda hisobot ham kutadi.
- Bot kodi bilan ulangan, saytdagi hisobga bog'lanmagan eski chatlar hisobot olmaydi.
- HR va hisobchi Telegramini **AI hisobotlar** sahifasidagi "Telegramni ulash" orqali ulaydi. Ular hodisa xabarini olmaydi, faqat hisobot.

## Kanallar holati

| Holat | Ma'nosi |
|---|---|
| Navbatda, Tuzilmoqda | Hisob ketmoqda |
| Tekshirilgan | Raqamlar mos keldi, saytga joylangan |
| Tayyor | PDF yoki Excel sinab chizildi. Fayl har yuklashda joriy ruxsat bo'yicha yangidan chiziladi |
| Yetkazilgan | Telegram xabarni qabul qildi |
| Yetkazilmadi | Sababi yonida. Boshqa kanallarga ta'sir qilmaydi, alohida qayta yuboriladi |
| Demo, yuborilmagan | Demo tashkilot: Telegramga hech narsa ketmagan |

Navbat bazada saqlanadi. Server o'chib yonsa davom etadi. Server o'chiq paytda vaqti o'tgan hisobotlardan kunlikning oxirgi uchtasi, haftalik va oylikning oxirgi bittasi tiklanadi. Tuzish xato bersa besh marta, oralig'i uzayib, qayta uriniladi. Telegram xabari 48 soat davomida qayta uriniladi.

Excel "Xulosa" varag'ida har asosiy raqam yonida varaqdagi yozuvlardan qayta hisoblangan formula va "mos" belgisi turadi.

## Agent nima qilmaydi

Xodimni ayblamaydi, moliyaviy yozuvni tasdiqlamaydi, ish haqini, ruxsatni va hodisa holatini o'zgartirmaydi, hech narsani o'chirmaydi. Faqat hisobot, xabar, bildirishnoma va audit jadvallariga yozadi. Buni test har jadvalni oldin va keyin solishtirib tekshiradi.

## Demo

**AI hisobotlar** sahifasida: "Kunlik hisobotni hozir tuzish" va uchta kritik signal tugmasi. Tugmani ikkinchi marta bossangiz, takror signal qanday ushlanishini ko'rasiz. Tarixdagi yetti hisobot demo yozuvlardan xuddi shu dastur bilan tuzilgan.

## Cheklovlar

- Daromad va xarajat moduli hozircha faqat demo tashkilotda. Haqiqiy tashkilot hisobotida bu bo'lim o'rniga "ulanmagan" deb yoziladi.
- Claude bilan haqiqiy ulanish sinalmagan: kalit berilmagan. Adapter mahalliy soxta server bilan sinalgan.
- Haqiqiy Telegramga hisobot yuborilmagan: token berilmagan. Haqiqiy `bot.py` jarayoni soxta Telegram serveri bilan sinalgan.
- PDF ilovali xabar uchun bot 1.2, Excel nusxasi uchun 1.3 kerak. Eski bot hisobotni ilovasiz, matn va havola ko'rinishida yuboradi.
- Hisobot nusxalari muddatsiz saqlanadi, ichida xodim ismi va ish haqi bo'lishi mumkin. Baza zaxirasini himoyalang.
- Kritik hisobotning takror oralig'i (30 daqiqa) va hodisa xabarining takror pauzasi (60 soniya) alohida sozlanadi.

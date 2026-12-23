# Til va ko'rinish

## Uch til

Sayt, xatolar, PDF, Excel va Telegram xabarlari o'zbek, rus va ingliz tilida ishlaydi.

**Kim qaysi tilda ko'radi** (birinchi mos kelgani):

1. So'rovdagi `?lang=ru`
2. Hisobda tanlangan til (`users.language`). Yuqori paneldagi **UZ | RU | EN** yoki *Sozlamalar → Mening hisobim*
3. `Accept-Language` sarlavhasi (faqat hali til tanlamagan mijoz uchun)
4. Tashkilot tili (*Sozlamalar → Qoidalar*), standart o'zbekcha

Tanlov brauzerda ham, hisobda ham saqlanadi: boshqa kompyuterda kirsangiz, o'sha til ochiladi. Telegram xabari va hisobot PDF'i har menejerga o'z tilida boradi.

**Tarjima qilinmaydi:** odam yozgan matn. Ism, izoh, kamera, zona, ombor va davr nomi qanday kiritilgan bo'lsa, shunday chiqadi.

| Joy | Fayl |
|---|---|
| Sayt matnlari | `frontend/src/locales/uz.json`, `ru.json`, `en.json` |
| Server matnlari | `backend/app/locales/ru.json`, `en.json` (kalit: o'zbekcha matn) |
| Bot tugmalari va javoblari | `bot/tillar.py` |

Matn qo'shganda uchala tilga ham yozing. Test bo'sh qolgan yoki ortiqcha kalitni topadi: `pytest tests/test_i18n.py`.

Qo'yiladigan qiymatlar: `{0}` qiymat, `{0|событие|события|событий}` songa mos so'z shakli. Server lug'atida yana ikkitasi bor: `{0~}` o'zi ham tarjima qilinadi, kalitdagi `{0#}` faqat raqam o'rnini bildiradi.

**Hisobot:** raqamlar bitta o'zgarmas nusxadan olinadi, faqat matn tili almashadi. Shuning uchun eski hisobot ham istalgan tilda ochiladi. AI modeli ulangan bo'lsa, izohni oluvchilar tanlagan har tilda alohida yozadi, har biri alohida tekshiriladi. Biror tilda tekshiruvdan o'tmasa, o'sha tilda server qoidasi yozgan matn turadi.

## Yorug' va qorong'i ko'rinish

Standart holatda tizim sozlamasiga ergashadi. Yuqoridagi quyosh/oy tugmasi qo'lda almashtiradi, *Sozlamalar*da "Tizimdagidek"ga qaytariladi. Tanlov brauzerda saqlanadi.

Ranglar `frontend/src/index.css` boshida: `@theme` yorug' to'plam, `[data-theme="dark"]` qorong'isi. Komponentda to'g'ridan-to'g'ri rang yozilmaydi, token ishlatiladi. Video va surat ustidagi qatlamlar ikkala rejimda ham qorong'i to'plamda turadi (`data-theme="dark"`), aks holda qutilar va yozuvlar kadrda ko'rinmay qolardi.

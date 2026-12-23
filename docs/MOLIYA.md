# Moliyaviy tahlil

**Faqat demo tashkilotda ishlaydi** va faqat namuna hamda simulyatsiya yozuvlaridan foydalanadi. Bank, to'lov, buxgalteriya yoki soliq tizimiga ulanmagan. Haqiqiy tashkilotda bo'lim ko'rinmaydi, server so'rovni `403 demo_only` bilan rad etadi.

## Formula

```
moliyaviy natija = tasdiqlangan daromad − tasdiqlangan xarajat
```

Bu soddalashtirilgan operatsion natija, auditdan o'tgan sof foyda emas. Soliq, amortizatsiya, foiz va valyuta farqi **kirmaydi**. Pul `numeric(16,2)`, UZS.

## Tuzilishi

- **Bo'linma** (cost center): sex yoki ombor. Har ombor avtomatik bo'linma bo'ladi, sexlar *Sex va omborlar* sahifasida qo'shiladi.
- Yozuv bitta yoki bir nechta bo'linmaga **to'g'ridan-to'g'ri** yoziladi. Qatorlar yig'indisi yozuv summasiga teng.
- Bo'linmasi yo'q summa **taqsimlanmagan** bo'lib alohida ko'rinadi. Tizim uni bo'linmalarga o'zi bo'lib bermaydi.
- Bo'linmalar yig'indisi + taqsimlanmagan = tashkilot natijasi. Testda tekshiriladi.

## Yozuv holatlari

| Holat | Hisobga kiradimi | Keyingi qadam |
|---|---|---|
| Qoralama | yo'q | tahrirlash, yuborish, o'chirish |
| Tasdiq kutmoqda | yo'q | tasdiqlash, rad etish, qoralamaga qaytarish |
| Tasdiqlangan | **ha** | storno (sababi majburiy). O'chirib bo'lmaydi |
| Rad etilgan | yo'q | tarixda qoladi |
| Storno qilingan | yo'q | tarixda qoladi. To'g'ri summa yangi yozuv bilan kiritiladi |

Har amal kim, qachon va nega qilgani bilan audit jurnaliga tushadi.

## Hodisadan xarajatgacha

```
signal → menejer tekshiruvi → A. ehtimoliy xavf → B. taklif → C. tasdiqlangan zarar
                                 (hisobga kirmaydi)  (kirmaydi)   yoki D. rad etilgan
```

1. Odam, transport yoki zona signalining **o'zi hech qanday summani bildirmaydi**. Baho uchun miqdor va qiymat kerak: hujjat qatoridan yoki qo'lda kiritilgan.
2. Hujjatda 8 ta, kuzatuvda 11 ta bo'lsa, farq × hujjatdagi birlik qiymati taklif qilinadi. Menejer qabul qiladi yoki o'zgartiradi.
3. Taklif uchun menejer hodisani **"tovar nomuvofiqligi"** deb tasdiqlashi shart.
4. Hisobchi, direktor yoki ega tasdiqlaydi yoki rad etadi. Hodisa shu orada qayta ochilgan bo'lsa, tasdiqlab bo'lmaydi.
5. Zarar hodisa bo'lgan omborga yoziladi.

Hisobchi kamera hodisasini ochmaydi, lekin yozuvda asosini ko'radi: hodisa raqami, vaqti, joyi, menejer xulosasi, hujjat va hisob.

## Ish haqi

Davr **yakunlanganda** bitta tasdiqlangan xarajat yozuvi paydo bo'ladi va xodimlarning *Moliyaviy bo'linma* maydoni bo'yicha qatorlarga ajraladi. Bo'linmasi ko'rsatilmagan xodim taqsimlanmagan qatorga tushadi. Takror yozishni bazadagi noyob indeks to'sadi. Ish haqini qo'lda xarajat qilib kiritib bo'lmaydi.

## Ruxsatlar

| | Ega, direktor | Hisobchi | Menejer | HR, kuzatuvchi |
|---|---|---|---|---|
| Moliyani ko'rish, eksport | ha | ha | yo'q | yo'q |
| Yozuv kiritish, tasdiqlash, storno | ha | ha | yo'q | yo'q |
| Hodisa bo'yicha baho va taklif | ha | yo'q | ha | yo'q |

## Demo ssenariylar

| | Qayerda |
|---|---|
| A, B. Daromad yoki xarajat | *Moliyaviy ko'rinish*: **Daromad keldi**, **Xarajat chiqdi** |
| C. Hujjatli hodisa | *Moliyaviy ko'rinish*: **Omborda nomuvofiqlik** |
| D. Ehtimoliy xavf | Hodisa kartasi: **Bahoni qabul qilish** |
| E. Tasdiqlash yoki rad etish | *Xarajatlar* → yozuv |
| F. Ish haqini yakunlash | *Ish haqi* → davr → **Yakunlash** |
| G. Tiklash | Yuqori panel: **Demoni tiklash** |

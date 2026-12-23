# Aniqlash modeli

| | |
|---|---|
| Fayl | `yolox_tiny_coco.onnx`, 20 MB |
| Model | YOLOX-Tiny, Megvii. Rasmiy 0.1.1rc0 vazni, o'zgartirilmagan, faqat ONNX ko'rinishiga o'tkazilgan |
| Litsenziya | **Apache-2.0**, kod ham, vazn ham. Matni: [LICENSE](LICENSE). Tijoratda va yopiq kodli xizmatda ishlatish mumkin, shu fayl bilan birga tarqatilsin |
| O'rgatilgan to'plam | COCO 2017 |
| SHA-256 | `59941d6294d427f0ce54234df573b4c4ff90486f5ff5fd78c39aa7b9d06c0a64` |
| Ishga tushirish | ONNX Runtime (MIT), protsessorda. Videokarta kerak emas |

Tekshirish: `python detektor.py rasm.jpg` (`bot/` papkasida).

## Nega aynan shu

Avvalgi YOLOv8n AGPL-3.0 litsenziyali edi. Nomzodlar bir xil sharoitda o'lchandi: kamera kadri kabi 16:9 ga qirqilgan 490 ta COCO rasmi va ichida odam yo'q 500 ta xona rasmi.

| Model | Litsenziya | Odam AP | Transport AP | Tezlik* | Xulosa |
|---|---|---|---|---|---|
| YOLOv8n (eski) | AGPL-3.0 | 0,488 | 0,408 | 26 kadr/s | Yopiq mahsulotga bepul yaramaydi |
| **YOLOX-Tiny** | Apache-2.0 | 0,488 | 0,388 | 24 kadr/s | **Tanlandi** |
| YOLOX-S | Apache-2.0 | 0,504 | 0,456 | 17 kadr/s | Kuchliroq kompyuter uchun |
| D-FINE-N | Apache-2.0 | 0,498 | 0,447 | 19 kadr/s | Rad etildi: demo zalda chelakni uzoq vaqt "odam" deb ko'rsatdi |

\* 4 yadroli protsessor, 960×540 kadr, faqat model. O'lchov umumiy rasmlarda qilingan, **sizning omboringizda emas**.

Ishlash chegarasida:

| | Bo'sh xonada soxta odam | Odam: to'g'ri / topildi | Transport: to'g'ri / topildi |
|---|---|---|---|
| YOLOv8n, 0,50 | 6 / 500 | 94% / 52% | 97% / 46% |
| YOLOX-Tiny, 0,70 | 7 / 500 | 90% / 57% | 90% / 53% |
| YOLOX-Tiny, 0,75 | 5 / 500 | 93% / 53% | 92% / 49% |

"Topildi" past ko'rinadi, chunki to'plamda juda mayda va yarmi to'silgan odamlar ko'p. Bitta kadr emas, ketma-ket kadrlar hisobga olinadi, shuning uchun amaldagi soxta signal bundan kam.

## Chegara nega 0,70

Har model ballni o'zicha taqsimlaydi: YOLOX dagi 0,70 YOLOv8n dagi 0,50 ga to'g'ri keladi. Yangilashda standart 0,50 da turgan kameralar 0,70 ga o'tadi, qo'lda sozlanganlari o'zgarmaydi: ularni ko'rib chiqing. Soxta signal ko'p bo'lsa 0,75 ga ko'taring.

## Boshqa model

O'zingiz o'rgatgan YOLOX (masalan, kaska yoki forklift bilan) ham ulanadi: `eksport.py` bilan ONNX qiling va `.env` da `DETEKTOR_MODEL` ga yo'lini yozing. Hodisa odam, velosiped, avtomobil, mototsikl, avtobus va yuk mashinasi uchun yaratiladi, yangi sinf uchun kodga qo'shimcha kerak.

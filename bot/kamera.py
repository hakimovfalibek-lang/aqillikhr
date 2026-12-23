"""Kameradagi odam paydo bo'lishi / chiqib ketishini aniqlab, botga yuboradi.

Sayt ulangan bo'lsa (AQILLIK_API_URL), qo'shimcha: transport, saytda chizilgan zonalar va jonli kadr.
"""
import os, time
from dotenv import load_dotenv

load_dotenv()
from detektor import Detektor, ModelXatosi  # noqa: E402  (.env o'qilgandan keyin)
from yuboruvchi import Nazorat, Oqim, Yuboruvchi  # noqa: E402  (.env o'qilgandan keyin)

MANBA = os.getenv("KAMERA_URL", "0")   # "0" = noutbuk kamerasi yoki rtsp://...
MANBA = int(MANBA) if MANBA.isdigit() else MANBA
NOMI = os.getenv("KAMERA_NOMI", "Ombor A")

try:
    model = Detektor()
except ModelXatosi as e:
    raise SystemExit(str(e)) from None
yub = Yuboruvchi(NOMI)
nazorat = Nazorat(yub, model.nomlar, model.nomi, MANBA)   # saytsiz: faqat odam, standart chegara
cap = Oqim(MANBA)
bor, ketma_ket, oxirgi = False, 0, 0.0

while True:
    kadr, vaqt = cap.oqi()
    if kadr is None:
        print("Kamera uzildi, qayta ulanmoqda...")
        yub.uzildi("Kamera uzildi, qayta ulanmoqda")
        cap.yop()
        time.sleep(3)
        cap = Oqim(MANBA)
        continue
    yub.kadr(kadr)
    boshlandi = time.perf_counter()
    natija = model(kadr, nazorat.sinflar, nazorat.ishonch)
    nazorat.kadr(natija, kadr, vaqt, (time.perf_counter() - boshlandi) * 1000)
    odamlar = [ball for sinf, ball, _ in natija if sinf == "person"]
    if len(odamlar):
        ketma_ket += 1
        oxirgi = time.time()
        if not bor and ketma_ket >= 5:       # tasodifiy xatoni filtrlash
            bor = True
            yub.hodisa(f"Odam paydo bo'ldi ({len(odamlar)} kishi)", nazorat.rasm(kadr),
                       max(odamlar), model.nomi, vaqt, nazorat.maydonlar("person_appeared"))
    else:
        ketma_ket = 0
        if bor and time.time() - oxirgi > 10:  # 10 soniya ko'rinmadi
            bor = False
            yub.hodisa("Odam kadrdan chiqib ketdi", kadr, vaqt=vaqt)

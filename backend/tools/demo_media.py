"""Demo kameralar uchun media tayyorlaydi: haqiqiy video + detektorning (bot/detektor.py) haqiqiy natijasi.

Natija app/demo_media/<nom>/: video.webm, tracks.json (har kadrdagi qutilar), frames/<soniya>.jpg.
Tayyor fayllar loyihada bor. Vosita faqat model yoki video almashganda kerak va bot muhitida ishlaydi:

    python backend/tools/demo_media.py                          # tayyor video ustida faqat qutilarni qayta hisoblash
    python backend/tools/demo_media.py --manba <mp4 papkasi>    # videoning o'zini ham qaytadan tayyorlash

Manba: github.com/intel-iot-devkit/sample-videos, CC BY 4.0.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT.parent / "bot"))
FPS, W, H = 12, 960, 540
# nom: (fayl, [(boshi, oxiri), ...]) — hech narsa bo'lmaydigan joylar qirqilgan
MEDIA = {"zal": ("worker-zone-detection", [(2, 57)]), "yolak": ("store-aisle-detection", [(8, 58)]),
         "hovli": ("person-bicycle-car-detection", [(1, 8), (14, 20.5), (26.5, 30), (40, 50.5)]), "koridor": ("people-detection", [(1.5, 7.5), (14.5, 21.5), (27.5, 35.5), (43, 48)])}


def tayyorla(d: Path, manba: str, fayl: str, qismlar: list) -> None:
    import cv2

    (d / "frames").mkdir(parents=True, exist_ok=True)
    kes = "+".join(f"between(t,{x},{y})" for x, y in qismlar)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", f"{manba}/{fayl}.mp4", "-an", "-vf", f"fps={FPS},select='{kes}',setpts=N/{FPS}/TB,scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}",
                    "-r", str(FPS), "-c:v", "libx264", "-preset", "slow", "-crf", "27", "-g", str(FPS), "-pix_fmt", "yuv420p", str(d / "video.mp4")], check=True)
    cap, i = cv2.VideoCapture(str(d / "video.mp4")), 0
    while (k := cap.read()[1]) is not None:
        if i % FPS == 0:
            cv2.imwrite(str(d / "frames" / f"{i // FPS}.jpg"), cv2.resize(k, (854, 480), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 72])
        i += 1
    # Brauzer uchun VP9: hamma zamonaviy brauzerda ochiladi. Kadrlar soni o'zgarmaydi, qutilar mos qoladi
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(d / "video.mp4"), "-c:v", "libvpx-vp9", "-b:v", "0", "-crf", "36", "-g", str(FPS), "-row-mt", "1", "-cpu-used", "3", str(d / "video.webm")], check=True)
    (d / "video.mp4").unlink()


def main() -> None:
    import cv2
    from detektor import Detektor
    from tahlil import SINFLAR, Kuzatuvchi

    p = argparse.ArgumentParser()
    p.add_argument("--manba")
    p.add_argument("--faqat", default="")
    p.add_argument("--chegara", type=float, default=0.5, help="Shundan past ball umuman yozilmaydi. Kamera sozlamasidagi chegara bundan yuqori bo'ladi")
    a = p.parse_args()
    model = Detektor()
    for nom, (fayl, qismlar) in MEDIA.items():
        if a.faqat and a.faqat != nom:
            continue
        d = ROOT / "app" / "demo_media" / nom
        if a.manba:
            tayyorla(d, a.manba, fayl, qismlar)
        cap, kuz, i, kadrlar = cv2.VideoCapture(str(d / "video.webm")), Kuzatuvchi(), 0, []     # brauzer ko'rsatadigan kadrning aynan o'zi
        while (k := cap.read()[1]) is not None:
            kadrlar.append([[t.id, t.sinf, round(t.ishonch, 3), *(round(v, 4) for v in t.quti)] for t in kuz.yangila(model(k, list(SINFLAR), a.chegara), i / FPS)])
            i += 1
        (d / "tracks.json").write_text(json.dumps({"key": nom, "fps": FPS, "width": W, "height": H, "frames_total": i, "duration": round(i / FPS, 2), "model": model.nomi, "confidence": a.chegara,
                                                   "source": f"intel-iot-devkit/sample-videos: {fayl}.mp4, CC BY 4.0", "frames": kadrlar}, separators=(",", ":")))
        print(nom, i, "kadr", flush=True)


if __name__ == "__main__":
    main()

"""Kadrdagi odam va transportni topish: ONNX model, ONNX Runtime (protsessorda, videokarta shart emas).

Standart model YOLOX-Tiny (Apache-2.0, bot/modellar/README.md). O'zingiz o'rgatgan YOLOX modelini DETEKTOR_MODEL bilan berish mumkin:
kirish `images` [1,3,H,W] BGR 0..255, tomonlari 32 ga karrali; chiqish `output` [1,N,5+sinflar]; metama'lumotda `names` (JSON). Yasash: modellar/eksport.py.
"""
import ast
import json
import os
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort

ASOSIY = Path(__file__).resolve().parent / "modellar" / "yolox_tiny_coco.onnx"
ENI = 640         # kadrning uzun tomoni shunga keltiriladi, nisbati buzilmaydi
TAKROR = 0.65     # bitta obyektga tushgan ikki quti shuncha ustma-ust bo'lsa, balli pasti tashlanadi
ISHONCH = 0.70    # standart chegara. Model ballari har xil taqsimlanadi: bu YOLOv8n dagi 0,50 ga to'g'ri keladi (o'lchov: modellar/README.md)


class ModelXatosi(RuntimeError):
    pass


def model_yoli() -> Path:
    """DETEKTOR_MODEL, bo'lmasa loyihadagi model. Eski .env dagi YOLO_MODEL=*.pt e'tiborga olinmaydi: bunday faylni endi o'qib bo'lmaydi."""
    if os.getenv("DETEKTOR_MODEL"):
        return Path(os.environ["DETEKTOR_MODEL"])
    if os.getenv("YOLO_MODEL"):
        print(f"YOLO_MODEL={os.environ['YOLO_MODEL']} endi ishlatilmaydi, o'rniga {ASOSIY.name}. Bu qatorni .env dan o'chirsangiz bo'ladi.")
    return ASOSIY


class Detektor:
    def __init__(self, yol: str | Path | None = None):
        self.yol = Path(yol) if yol else model_yoli()
        if not self.yol.is_file():
            raise ModelXatosi(f"Model topilmadi: {self.yol}. Arxivdagi bot/modellar papkasini ham ko'chiring.")
        o = ort.SessionOptions()
        o.intra_op_num_threads = int(os.getenv("DETEKTOR_OQIM") or os.getenv("OMP_NUM_THREADS") or 0)     # 0 = hamma yadro
        o.inter_op_num_threads = 1
        o.add_session_config_entry("session.intra_op.allow_spinning", "0")                                # kadr kutayotganda protsessor bekorga band bo'lmasin
        o.log_severity_level = 3
        try:
            self.net = ort.InferenceSession(str(self.yol), o, providers=["CPUExecutionProvider"])
            meta = self.net.get_modelmeta().custom_metadata_map
            self.nomlar = {int(k): v for k, v in ast.literal_eval(meta["names"]).items()}
            self.nomi = meta.get("nomi") or self.yol.stem
            n = self.net.run(["output"], {"images": np.zeros((1, 3, 64, 64), np.float32)})[0].shape
        except Exception as e:  # noqa: BLE001 (kutubxona har xil xato turlarini beradi)
            raise ModelXatosi(f"{self.yol.name} modelini ochib bo'lmadi: {type(e).__name__}. Kerakli shakl detektor.py boshida yozilgan.") from e
        if n[2] != 5 + len(self.nomlar) or self.nomlar.get(0) != "person":
            raise ModelXatosi(f"{self.yol.name}: sinflar ro'yxati mos emas yoki 0-sinf 'person' emas.")
        self._tor: dict[tuple[int, int], tuple[np.ndarray, np.ndarray]] = {}

    def _joylar(self, h: int, w: int) -> tuple[np.ndarray, np.ndarray]:
        """Model har katak uchun javob beradi. Katakning o'rni va qadami, piksel."""
        if (h, w) not in self._tor:
            xy, qadam = [], []
            for q in (8, 16, 32):
                y, x = np.mgrid[0:h // q, 0:w // q]
                xy.append(np.stack([x, y], 2).reshape(-1, 2) * q)
                qadam.append(np.full((len(xy[-1]), 1), q))
            self._tor[h, w] = np.concatenate(xy).astype(np.float32), np.concatenate(qadam).astype(np.float32)
        return self._tor[h, w]

    def __call__(self, kadr: np.ndarray, sinflar: list[int], ishonch: float) -> list[tuple[str, float, tuple[float, float, float, float]]]:
        """[(sinf, ishonch, (x, y, eni, bo'yi))]: koordinata kadrga nisbatan 0..1, ishonch modelning o'zi bergan ball. Balandan pastga."""
        bh, bw = kadr.shape[:2]
        m = ENI / max(bh, bw)
        kh, kw = max(1, round(bh * m)), max(1, round(bw * m))
        x = np.full((-(-kh // 32) * 32, -(-kw // 32) * 32, 3), 114, np.uint8)
        x[:kh, :kw] = cv2.resize(kadr, (kw, kh), interpolation=cv2.INTER_LINEAR)
        o = self.net.run(["output"], {"images": x.transpose(2, 0, 1)[None].astype(np.float32)})[0][0]
        ball = o[:, 4:5] * o[:, [5 + s for s in sinflar]]
        sinf, p = ball.argmax(1), ball.max(1)
        ok = np.flatnonzero(p >= ishonch)
        ok = ok[np.argsort(-p[ok])]
        xy, qadam = self._joylar(*x.shape[:2])
        markaz, yarim = o[ok, :2] * qadam[ok] + xy[ok], np.exp(o[ok, 2:4]) * qadam[ok] / 2
        a, b = np.clip((markaz - yarim) / (kw, kh), 0, 1), np.clip((markaz + yarim) / (kw, kh), 0, 1)
        natija: list = []
        for i, k in enumerate(ok):
            nom, q = self.nomlar[sinflar[sinf[k]]], (float(a[i, 0]), float(a[i, 1]), float(b[i, 0] - a[i, 0]), float(b[i, 1] - a[i, 1]))
            if q[2] <= 0 or q[3] <= 0 or any((nom == "person") == (n == "person") and ustma(q, r) > TAKROR for n, _, r in natija):
                continue                                      # bitta mashina ham "car", ham "truck" bo'lib chiqmasin; velosiped ustidagi odam esa alohida
            natija.append((nom, float(p[k]), q))
        return natija


def ustma(a, b) -> float:
    k = max(0.0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])) * max(0.0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    return k / (a[2] * a[3] + b[2] * b[3] - k) if k else 0.0


if __name__ == "__main__":      # tekshirish: python detektor.py rasm.jpg
    import sys
    import time
    d = Detektor()
    print(f"Model: {d.nomi}, {len(d.nomlar)} sinf")
    k = cv2.imread(sys.argv[1]) if len(sys.argv) > 1 else np.zeros((540, 960, 3), np.uint8)
    if k is None:
        sys.exit("Rasm ochilmadi")
    s = [i for i, n in d.nomlar.items() if n in ("person", "bicycle", "car", "motorcycle", "bus", "truck")]
    d(k, s, ISHONCH)
    t = time.perf_counter()
    for _ in range(10):
        r = d(k, s, ISHONCH)
    print(f"Tezlik: {(time.perf_counter() - t) * 100:.0f} ms, topildi: {json.dumps([(n, round(p, 2)) for n, p, _ in r])}")

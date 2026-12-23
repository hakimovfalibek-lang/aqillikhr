"""Serverda ishlaydigan haqiqiy provayder.

- Topish + tanish: dlib (HOG detektor, 5-nuqta, ResNet 128D; modellar CC0, PyPI: face-recognition-models)
- Tiriklik: MiniFASNet V2 + V1SE (Silent-Face-Anti-Spoofing, Apache-2.0), ONNX

CHEKLOV: passiv RGB tiriklik telefon/qog'oz rasmlarining ko'pini ushlaydi, lekin sertifikatlangan (ISO 30107-3) emas.
"""
import importlib.util
import io
import threading
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from .base import Analysis

LIVENESS_MODELS = {
    2.7: ("MiniFASNetV2.onnx", "b32929adc2d9c34b9486f8c4c7bc97c1b69bc0ea9befefc380e4faae4e463907"),
    4.0: ("MiniFASNetV1SE.onnx", "ebab7f90c7833fbccd46d3a555410e78d969db5438e169b6524be444862b3676"),
}
LIVENESS_URL = "https://github.com/yakhyo/face-anti-spoofing/releases/download/weights/"
MIN_FACE = 90  # piksel


class LocalProvider:
    def __init__(self, models_dir: Path):
        import dlib
        import onnxruntime as ort

        spec = importlib.util.find_spec("face_recognition_models")
        if spec is None or not spec.submodule_search_locations:
            raise ImportError("face_recognition_models")
        md = Path(spec.submodule_search_locations[0]) / "models"
        self._detect = dlib.get_frontal_face_detector()
        self._shape = dlib.shape_predictor(str(md / "shape_predictor_5_face_landmarks.dat"))
        self._embed = dlib.face_recognition_model_v1(str(md / "dlib_face_recognition_resnet_model_v1.dat"))
        paths = {scale: models_dir / f for scale, (f, _) in LIVENESS_MODELS.items()}
        self._fas = {s: ort.InferenceSession(str(p), providers=["CPUExecutionProvider"]) for s, p in paths.items()} \
            if all(p.is_file() for p in paths.values()) else {}
        self.has_liveness = bool(self._fas)
        self.name = "dlib-resnet128" + ("+minifasnet" if self.has_liveness else "")
        self._lock = threading.Lock()  # dlib obyektlari thread-safe emas

    def analyze(self, image: bytes) -> Analysis:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(image), formats=["JPEG", "PNG", "WEBP"])).convert("RGB")
        im.thumbnail((1280, 1280))
        a = np.array(im)
        with self._lock:
            faces = self._detect(a, 1)
            if len(faces) != 1:
                return Analysis(len(faces))
            f = faces[0]
            if f.width() < MIN_FACE:
                return Analysis(1, problem="too_small")
            emb = np.array(self._embed.compute_face_descriptor(a, self._shape(a, f), 1), dtype=np.float64)
        live = self._liveness(a, (f.left(), f.top(), f.width(), f.height())) if self._fas else None
        return Analysis(1, emb.tobytes(), live)

    def distance(self, a: bytes, b: bytes) -> float:
        return float(np.linalg.norm(np.frombuffer(a) - np.frombuffer(b)))

    def _liveness(self, img: np.ndarray, box: tuple[int, int, int, int]) -> float:
        scores = []
        for scale, sess in self._fas.items():
            x = self._crop(img, box, scale)[:, :, ::-1].astype(np.float32).transpose(2, 0, 1)[None]  # RGB→BGR, 0..255
            z = sess.run(None, {sess.get_inputs()[0].name: x})[0][0]
            e = np.exp(z - z.max())
            scores.append(float(e[1] / e.sum()))  # 1-sinf = haqiqiy yuz
        return sum(scores) / len(scores)

    @staticmethod
    def _crop(img: np.ndarray, box: tuple[int, int, int, int], scale: float) -> np.ndarray:
        H, W = img.shape[:2]
        x, y, w, h = box
        s = min((H - 1) / h, (W - 1) / w, scale)
        nw, nh, cx, cy = w * s, h * s, x + w / 2, y + h / 2
        left = min(max(cx - nw / 2, 0), W - 1 - nw)
        top = min(max(cy - nh / 2, 0), H - 1 - nh)
        part = img[int(max(top, 0)):int(top + nh) + 1, int(max(left, 0)):int(left + nw) + 1]
        return np.asarray(Image.fromarray(part).resize((80, 80), Image.BILINEAR))

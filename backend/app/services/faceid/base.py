"""Face ID provayder chegarasi. Besh xil operatsiya ataylab ajratilgan:

1. Webcam kadri     — brauzerda (sayt)        → hech narsani isbotlamaydi
2. Yuzni topish     — provider.analyze().faces
3. Yuzni tanish     — embedding va masofa
4. Tiriklik         — liveness (provayder qo'llasa; aks holda None)
5. Davomat qarori   — routers/faceid.py (barcha shartlar bajarilsa)
"""
from dataclasses import dataclass
from typing import Protocol


@dataclass
class Analysis:
    faces: int
    embedding: bytes | None = None      # float64 × 128
    liveness: float | None = None       # 0..1, None — provayder o'lchamaydi
    problem: str | None = None          # too_small va h.k.


class FaceProvider(Protocol):
    name: str
    has_liveness: bool

    def analyze(self, image: bytes) -> Analysis: ...
    def distance(self, a: bytes, b: bytes) -> float: ...

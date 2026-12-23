"""Obyektlarni kuzatish va zona nazorati. Sof Python: na OpenCV, na model kerak.

Bu fayl ikki joyda aynan bir xil turadi: bot/tahlil.py (jonli kamera) va backend/app/services/tahlil.py
(demo video ustida zonani qayta hisoblash). Tengligi testda tekshiriladi.

Koordinatalar kadrga nisbatan 0..1. Quti: (x, y, eni, bo'yi), (x, y) — yuqori chap burchak.
"""
from dataclasses import dataclass, field

# COCO sinflari: model haqiqatan biladiganlari. Forklift, poddon va quti bu ro'yxatda YO'Q
SINFLAR = {0: "person", 1: "bicycle", 2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}
TASDIQ = 3          # shuncha ketma-ket kadrda ko'ringan obyekt haqiqiy hisoblanadi
YOQOLISH = 1.5      # soniya: shuncha ko'rinmasa kuzatuv tugaydi


def guruh(sinf: str) -> str:
    return "person" if sinf == "person" else "vehicle"


@dataclass
class Trek:
    id: int
    sinf: str
    ishonch: float
    quti: tuple[float, float, float, float]
    boshi: float
    oxirgi: float
    kadrlar: int = 1
    ichida: dict = field(default_factory=dict)     # zona id -> tasdiqlangan holat
    sanoq: dict = field(default_factory=dict)      # zona id -> yangi holat ketma-ket necha kadr turibdi

    @property
    def tayanch(self) -> tuple[float, float]:
        """Obyekt yerga tegib turgan nuqta: qutining pastki o'rtasi."""
        x, y, w, h = self.quti
        return x + w / 2, y + h * 0.96


def iou(a, b) -> float:
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[0] + a[2], b[0] + b[2]), min(a[1] + a[3], b[1] + b[3])
    k = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    return k / (a[2] * a[3] + b[2] * b[3] - k) if k else 0.0


def yaqinlik(a, b) -> float:
    """0..1. Qutilar kesishsa IoU, tez harakatda markazlar masofasi ham hisobga olinadi."""
    dx, dy = a[0] + a[2] / 2 - b[0] - b[2] / 2, a[1] + a[3] / 2 - b[1] - b[3] / 2
    olcham = max(a[2], a[3], b[2], b[3]) or 1e-6
    return max(iou(a, b), 0.5 * (1 - (dx * dx + dy * dy) ** 0.5 / olcham))


class Kuzatuvchi:
    """Kadrlar orasida bir obyektga bitta raqam beradi."""

    def __init__(self, chegara: float = 0.18):
        self.treklar: list[Trek] = []
        self.keyingi, self.chegara = 1, chegara

    def yangila(self, qutilar: list[tuple[str, float, tuple]], t: float) -> list[Trek]:
        """qutilar: [(sinf, ishonch, quti)]. Shu kadrda ko'ringan va tasdiqlangan treklarni qaytaradi."""
        self.treklar = [k for k in self.treklar if t - k.oxirgi <= YOQOLISH]
        juft = sorted(((yaqinlik(k.quti, q[2]), i, j) for i, k in enumerate(self.treklar) for j, q in enumerate(qutilar) if guruh(k.sinf) == guruh(q[0])), reverse=True)
        band_t, band_q = set(), set()
        for ball, i, j in juft:
            if ball < self.chegara or i in band_t or j in band_q:
                continue
            band_t.add(i)
            band_q.add(j)
            k, (sinf, ishonch, quti) = self.treklar[i], qutilar[j]
            if ishonch >= k.ishonch or sinf == k.sinf:
                k.sinf = sinf
            k.ishonch, k.quti, k.oxirgi, k.kadrlar = ishonch, tuple(quti), t, k.kadrlar + 1
        for j, (sinf, ishonch, quti) in enumerate(qutilar):
            if j not in band_q:
                self.treklar.append(Trek(self.keyingi, sinf, ishonch, tuple(quti), t, t))
                self.keyingi += 1
        return [k for k in self.treklar if k.oxirgi == t and k.kadrlar >= TASDIQ]


def ichidami(nuqta: tuple[float, float], kopburchak) -> bool:
    x, y = nuqta
    ha, n = False, len(kopburchak)
    for i in range(n):
        (x1, y1), (x2, y2) = kopburchak[i], kopburchak[i - 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            ha = not ha
    return ha


class ZonaNazorati:
    """Kuzatilayotgan obyekt zonaga kirdi yoki chiqdi. Zona: {id, polygon, objects, direction, cooldown_seconds}."""

    def __init__(self, zonalar: list[dict]):
        self.zonalar = zonalar
        self.oxirgi: dict[tuple, float] = {}

    def yangila(self, treklar: list[Trek], t: float) -> list[dict]:
        natija = []
        for k in treklar:
            for z in self.zonalar:
                if guruh(k.sinf) not in z["objects"]:
                    continue
                zid, yangi, eski = z["id"], ichidami(k.tayanch, z["polygon"]), k.ichida.get(z["id"], False)
                if yangi == eski:
                    k.sanoq[zid] = 0
                    continue
                k.sanoq[zid] = k.sanoq.get(zid, 0) + 1
                if k.sanoq[zid] < TASDIQ:      # chegara ustida titrash hodisa emas
                    continue
                k.ichida[zid], k.sanoq[zid] = yangi, 0
                yonalish = "enter" if yangi else "exit"
                kalit = (zid, guruh(k.sinf), yonalish)
                if z.get("direction", "enter") not in (yonalish, "both") or t - self.oxirgi.get(kalit, -1e9) < z.get("cooldown_seconds", 30):
                    continue
                self.oxirgi[kalit] = t
                natija.append({"zona": zid, "yonalish": yonalish, "trek": k.id, "sinf": k.sinf, "ishonch": k.ishonch, "quti": k.quti, "t": t})
        return natija

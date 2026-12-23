"""Demo kameralar: ochiq litsenziyali haqiqiy video va detektorning (bot/detektor.py) shu video ustidagi haqiqiy natijasi (tools/demo_media.py).

Zona hodisalari saqlangan emas: ular har safar JORIY zonalar bo'yicha haqiqiy qutilardan hisoblanadi.
"""
import json
import math
from functools import lru_cache
from pathlib import Path

from .. import models as m
from ..config import BASE_DIR
from ..errors import not_found
from .tahlil import Trek, ZonaNazorati, guruh

ROOT = BASE_DIR / "app" / "demo_media"
MIN_LIFE = 1.0       # soniya: bundan qisqa ko'ringan obyekt hodisa bermaydi
PERSON_GAP = 15.0    # odam oqimi har kishiga alohida hodisa bo'lib ketmasin


@lru_cache(maxsize=16)
def tracks(key: str) -> dict:
    f = ROOT / key / "tracks.json"
    if not key.isalnum() or not f.is_file():
        raise not_found("Demo video")
    d = json.loads(f.read_text("utf-8"))
    peak: dict[int, list] = {}   # trek -> [eng yuqori ishonch, boshi, oxiri, guruh]
    for i, fr in enumerate(d["frames"]):
        t = i / d["fps"]
        for tid, cls, conf, *_ in fr:
            p = peak.setdefault(tid, [0.0, t, t, guruh(cls)])
            p[0], p[2] = max(p[0], conf), t
    d["peak"] = peak
    return d


def file(key: str, name: str) -> Path:
    tracks(key)
    return ROOT / key / name


def allowed(cam: m.Camera, d: dict) -> set[int]:
    """Kamera sozlamasidan o'tgan treklar: sinf yoqilgan va ishonch chegaradan yuqori."""
    on = {"person": cam.detect_person, "vehicle": cam.detect_vehicle}
    return {t for t, (conf, _, _, g) in d["peak"].items() if conf >= float(cam.min_confidence) and on[g]}


def boxes_at(cam: m.Camera, t: float) -> list[dict]:
    d = tracks(cam.demo_media)
    ok, i = allowed(cam, d), min(max(round(t * d["fps"]), 0), len(d["frames"]) - 1)
    return [{"track": b[0], "label": b[1], "confidence": b[2], "box": b[3:7]} for b in d["frames"][i] if b[0] in ok]


def still(key: str, at: float, track: int | None) -> dict:
    """Kichik rasm: saqlangan kadrlar butun soniyada, shuning uchun quti ham aynan o'sha kadrnikidan olinadi."""
    d = tracks(key)
    last = int((len(d["frames"]) - 1) / d["fps"])
    for s in (math.ceil(at), math.floor(at), math.ceil(at) + 1):
        b = next((b for b in d["frames"][s * d["fps"]] if b[0] == track), None) if track is not None and 0 <= s <= last else None
        if b:
            return {"key": key, "at": at, "frame": s, "boxes": [{"track": b[0], "label": b[1], "confidence": b[2], "box": b[3:7]}]}
    return {"key": key, "at": at, "frame": min(round(at), last), "boxes": []}


def cues(cam: m.Camera) -> list[dict]:
    """Video davomidagi hodisalar: odam, transport va zona. Hammasi haqiqiy qutilardan."""
    d = tracks(cam.demo_media)
    ok, fps, out, seen, last_person, chegara = allowed(cam, d), d["fps"], [], set(), -1e9, float(cam.min_confidence)
    zones = [z for z in cam.zones if z.is_active]
    guard = ZonaNazorati([{"id": str(z.id), "polygon": z.polygon, "objects": z.objects, "direction": z.direction, "cooldown_seconds": z.cooldown_seconds} for z in zones])
    live: dict[int, Trek] = {}
    for i, fr in enumerate(d["frames"]):
        t, now = i / fps, []
        for tid, cls, conf, *box in fr:
            if tid not in ok or conf < chegara:   # hodisa faqat o'sha kadrda ham chegaradan o'tgan qutidan
                continue
            k = live.setdefault(tid, Trek(tid, cls, conf, tuple(box), t, t))
            k.sinf, k.ishonch, k.quti, k.oxirgi = cls, conf, tuple(box), t
            now.append(k)
            conf_, start, end, g = d["peak"][tid]
            if tid not in seen and end - start >= MIN_LIFE and t - start >= 0.5:
                seen.add(tid)
                if g == "vehicle" or t - last_person >= PERSON_GAP:
                    last_person = t if g == "person" else last_person
                    out.append({"id": f"{g}-{tid}", "type": g, "t": round(t, 2), "track": tid, "object": cls, "confidence": conf, "box": list(box), "zone_id": None, "zone": None, "direction": None})
        names = {str(z.id): z.name for z in zones}
        for v in guard.yangila(now, t):
            out.append({"id": f"zone-{v['zona'][:8]}-{v['trek']}-{i}", "type": "zone", "t": round(t, 2), "track": v["trek"], "object": v["sinf"], "confidence": v["ishonch"], "box": list(v["quti"]),
                        "zone_id": v["zona"], "zone": names[v["zona"]], "direction": v["yonalish"]})
    return sorted(out, key=lambda c: c["t"])

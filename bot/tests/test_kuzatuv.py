"""Haqiqiy kuzatuv zanjiri: video oqimi -> kamera.py (haqiqiy YOLOX modeli) -> tracker va zona -> backend -> jonli tasvir.

Video: ochiq litsenziyali haqiqiy yozuv (backend/app/demo_media, CC BY 4.0). Bu jismoniy RTSP kamera sinovi EMAS.
"""
import json
import struct
import subprocess
import sys
import time

import requests
from muhit import BACK, BOT, kut
from test_bot import m  # noqa: F401  (fixture)


def ishga_tushir(m, nom):
    env = {**m.env, "KAMERA_URL": str(BACK / "app" / "demo_media" / nom / "video.webm"), "KAMERA_NOMI": "Ombor A", "BOT_EVENT_URL": f"http://127.0.0.1:{m.ep}/event"}
    return subprocess.Popen([sys.executable, str(BOT / "kamera.py")], cwd=m.tmp, env=env)


def kadrlar(m, cid, soniya=6):
    """Brauzer o'qiydigan oqim: >II uzunliklar, JSON va JPEG."""
    out, buf, t = [], b"", time.time() + soniya
    with m.s.get(f"http://127.0.0.1:{m.bp}/api/v1/cameras/{cid}/stream", stream=True, timeout=10) as r:
        assert r.status_code == 200, r.text
        for b in r.iter_content(65536):
            buf += b
            while len(buf) >= 8:
                a, z = struct.unpack(">II", buf[:8])
                if len(buf) < 8 + a + z:
                    break
                out.append((json.loads(buf[8:8 + a]), buf[8 + a:8 + a + z]))
                buf = buf[8 + a + z:]
            if time.time() > t:
                break
    return out


def hodisalar(m, tur):
    return m.api("GET", f"/events?scope=all&category={tur}")["items"]


def test_odam_zona_va_jonli_tasvir(m):  # noqa: F811
    cam = m.api("GET", "/cameras")[0]
    zona = [[0.02, 0.30], [0.33, 0.62], [0.24, 0.98], [0.0, 0.98]]
    m.api("POST", f"/cameras/{cam['id']}/zones", name="Xavfli hudud", polygon=zona, objects=["person"], direction="enter", severity="critical", cooldown_seconds=30)
    m.bot_on()
    kam = ishga_tushir(m, "zal")
    try:
        c = kut(lambda: (c := m.api("GET", "/cameras")[0])["state"] == "online" and c, 45, "kamera online")
        assert c["mode"] in ("connecting", "live") and "/" not in (c["vision"].get("source") or "")
        ks = kut(lambda: [k for k in kadrlar(m, cam["id"], 3) if k[1]], 15, "jonli kadr")
        assert ks[0][1][:2] == b"\xff\xd8" and m.api("GET", "/cameras")[0]["mode"] == "live"
        z = kut(lambda: hodisalar(m, "zone_breach"), 45, "zona hodisasi")[0]
        e = m.api("GET", f"/events/{z['id']}")
        assert e["object_type"] == "person" and e["track_id"] and e["severity"] == "critical" and e["zone_rule"]["name"] == "Xavfli hudud" and e["ai_confidence"] >= 0.5 and not e["is_simulated"] and e["source"] == "camera"
        b = next(x for x in e["detections"] if x["track"] == e["track_id"])["box"]
        x, y = b[0] + b[2] / 2, b[1] + b[3]                                  # oyoq nuqtasi haqiqatan ko'pburchak ichida yoki chegarasida
        assert 0 <= x <= 0.36 and 0.28 <= y <= 1.0
        img = kut(lambda: next((v for v in m.api("GET", f"/events/{z['id']}")["evidence_items"] if v["kind"] == "image"), None), 10, "dalil rasmi")
        assert m.s.get(f"http://127.0.0.1:{m.bp}/api/v1/events/{z['id']}/evidence/{img['id']}").content[:2] == b"\xff\xd8"
        assert len(hodisalar(m, "zone_breach")) == 1                          # bitta kirish = bitta hodisa
        ai = {a["key"]: a for a in m.api("GET", "/monitoring")["ai"]}
        assert ai["person"]["state"] == "running" and ai["person"]["model"] == "yolox_tiny" and ai["ppe"]["state"] == "not_available"
        print("ZONA:", e["ai_confidence"], "TREK:", e["track_id"], "FPS:", m.api("GET", "/cameras")[0]["measured_fps"], "QUTILI KADR:", sum(bool(k[0]["boxes"]) for k in ks), "/", len(ks), "JONLI:", [(k[0]["fps"], k[0]["inference_ms"]) for k in kadrlar(m, cam["id"], 3)][-2:])
    finally:
        kam.kill()
        kam.wait()
    kut(lambda: m.api("GET", "/cameras")[0]["mode"] != "live", 15, "to'xtagan kamera LIVE bo'lib qolmasin")


def test_transport_va_transport_zonasi(m):  # noqa: F811
    cam = m.api("GET", "/cameras")[0]
    m.api("POST", f"/cameras/{cam['id']}/zones", name="Yuk mashinasi yo'li", polygon=[[0.04, 0.50], [0.62, 0.42], [0.80, 0.99], [0.04, 0.99]], objects=["vehicle"], direction="both", severity="critical", cooldown_seconds=30)
    m.bot_on()
    kam = ishga_tushir(m, "hovli")
    try:
        v = kut(lambda: [x for x in hodisalar(m, "vehicle_detected") if x["object_type"] == "car"], 60, "transport")[0]
        e = m.api("GET", f"/events/{v['id']}")
        assert e["ai_confidence"] >= 0.5 and "avtomobil" in e["description"].lower() and e["person_count"] is None
        z = kut(lambda: hodisalar(m, "zone_breach"), 45, "transport zonasi")[0]
        assert z["object_type"] in ("car", "truck", "bus", "motorcycle", "bicycle")   # odam bu zonaga taalluqli emas
        print("TRANSPORT:", e["object_type"], e["ai_confidence"], "ZONA:", z["object_type"])
        assert not [x for x in m.api("GET", "/events?scope=all")["items"] if x["category"] in ("ppe_violation", "fall_detected")]
    finally:
        kam.kill()
        kam.wait()
    requests.get(f"http://127.0.0.1:{m.bp}/api/health", timeout=5)

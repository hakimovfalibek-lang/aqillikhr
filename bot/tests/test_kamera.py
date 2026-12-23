"""Haqiqiy zanjir: video -> kamera.py (haqiqiy YOLOX modeli) -> bot.py -> backend -> PostgreSQL.

Video demo yozuvning bitta kadridan yasaladi (Intel IoT DevKit, CC BY 4.0), jismoniy kamera sinovi emas.
"""
import subprocess
import sys

import cv2
import numpy as np
import requests
from muhit import BACK, BOT, kut
from test_bot import m  # noqa: F401  (fixture)


def video(yol, bosh=20, odam=90):
    k = cv2.resize(cv2.imread(str(BACK / "app" / "demo_media" / "zal" / "frames" / "35.jpg")), (960, 540))
    w = cv2.VideoWriter(str(yol), cv2.VideoWriter_fourcc(*"mp4v"), 10, (960, 540))
    for i in range(bosh):
        w.write(np.full_like(k, 60))
    for i in range(odam):
        w.write(np.roll(k, i % 7, axis=1))
    w.release()


def test_modeldan_saytgacha(m):  # noqa: F811
    video(m.tmp / "k.mp4")
    m.bot_on()
    m.ulash(42)
    env = {**m.env, "KAMERA_URL": str(m.tmp / "k.mp4"), "KAMERA_NOMI": "Ombor A", "BOT_EVENT_URL": f"http://127.0.0.1:{m.ep}/event"}
    kam = subprocess.Popen([sys.executable, str(BOT / "kamera.py")], cwd=m.tmp, env=env)
    try:
        c = kut(lambda: (c := m.api("GET", "/cameras")[0])["state"] == "online" and c, 45, "kamera online")
        assert c["snapshot_at"]
        it = kut(lambda: m.api("GET", "/events")["items"], 30, "hodisa")
        e = m.api("GET", f"/events/{it[0]['id']}")
        assert 0.5 < e["ai_confidence"] <= 1 and e["ai_model"] == "yolox_tiny" and e["person_count"] == 2
        assert "Odam paydo bo'ldi (2 kishi)" in str(e)
        x = kut(lambda: m.tg.xabarlar and m.tg.xabarlar[0], 20, "telegram")
        assert x["rasm"][:3] == b"\xff\xd8\xff"

        def klip():
            return next((v for v in m.api("GET", f"/events/{e['id']}")["evidence_items"] if v["kind"] == "video"), None)
        v = kut(klip, 40, "klip")
        r = m.s.get(f"http://127.0.0.1:{m.bp}/api/v1/events/{e['id']}/evidence/{v['id']}")
        (m.tmp / "o.mp4").write_bytes(r.content)
        p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name:format=duration", "-of", "csv=p=0", str(m.tmp / "o.mp4")], capture_output=True, text=True).stdout.split()
        print("KLIP:", p, "ISHONCH:", e["ai_confidence"], "FPS:", m.api("GET", "/cameras")[0]["measured_fps"])
        assert p[0] == "h264" and 3 < float(p[1]) < 15
    finally:
        kam.kill()
        kam.wait()
    requests.get(f"http://127.0.0.1:{m.bp}/api/health", timeout=5)

"""Jonli kuzatuv: tracker, zona mantiqi, qurilma shartnomasi, jonli oqim, demo muhit va bildirishnomalar."""
import json
import struct
import uuid
from datetime import timedelta
from io import BytesIO
from pathlib import Path

import pytest
from conftest import _HASH, PASSWORD, World, at, jpeg, send
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import func, select

from app import models as m
from app.main import app
from app.services import demo, demo_media, live
from app.services.tahlil import Kuzatuvchi, ZonaNazorati, ichidami
from app.timeutil import now

V = "/api/v1"
SQ = [[0.4, 0.4], [0.8, 0.4], [0.8, 0.9], [0.4, 0.9]]


def cam_of(c, media):
    return next(x for x in c.get(V + "/cameras").json() if x["media"] and x["media"]["key"] == media)


# ---------- Tracker va zona ----------
def test_engine_is_same_file_on_camera_and_server():
    root = Path(__file__).resolve().parent.parent
    assert (root / "app/services/tahlil.py").read_bytes() == (root.parent / "bot/tahlil.py").read_bytes()


def test_point_in_polygon_including_concave():
    u = [[0, 0], [1, 0], [1, 1], [0.7, 1], [0.7, 0.3], [0.3, 0.3], [0.3, 1], [0, 1]]   # U shakli
    assert ichidami((0.15, 0.8), u) and ichidami((0.85, 0.8), u) and ichidami((0.5, 0.1), u)
    assert not ichidami((0.5, 0.8), u) and not ichidami((1.2, 0.5), u)


def test_tracker_keeps_identity_when_people_pass_each_other():
    k = Kuzatuvchi()
    for i in range(40):
        x = i * 0.02
        r = k.yangila([("person", 0.9, (0.05 + x, 0.30, 0.10, 0.4)), ("person", 0.8, (0.85 - x, 0.52, 0.10, 0.4)), ("car", 0.9, (0.4, 0.05, 0.2, 0.15))], i / 10)
    assert [(t.id, t.sinf) for t in sorted(r, key=lambda t: t.id)] == [(1, "person"), (2, "person"), (3, "car")]
    assert next(t for t in r if t.id == 1).quti[0] > 0.8            # chapdan boshlagan o'ngda, raqami o'sha
    assert k.yangila([("person", 0.9, (0.1, 0.1, 0.1, 0.3))], 10.0) == []   # uzoq uzilishdan keyin yangi obyekt, hali tasdiqlanmagan


def walk(zones, xs, dt=0.1, cls="person", start=0.0):
    """Obyektning tayanch nuqtasi (x, ~0.6) bo'ylab yuradi."""
    k, z, out = Kuzatuvchi(), ZonaNazorati(zones), []
    for i, x in enumerate(xs):
        out += z.yangila(k.yangila([(cls, 0.9, (x - 0.05, 0.216, 0.10, 0.40))], start + i * dt), start + i * dt)
    return out


def zone(**kw):
    return {"id": "z1", "polygon": SQ, "objects": ["person"], "direction": "enter", "cooldown_seconds": 30, **kw}


def test_zone_breach_needs_real_crossing():
    path = [0.1 + i * 0.02 for i in range(40)]                       # tashqaridan ichkariga va narigi tomonga
    r = walk([zone()], path)
    assert [(v["yonalish"], v["sinf"]) for v in r] == [("enter", "person")] and 0.4 < r[0]["quti"][0] + 0.05 < 0.5
    assert [v["yonalish"] for v in walk([zone(direction="both")], path)] == ["enter", "exit"]
    assert [v["yonalish"] for v in walk([zone(direction="exit")], path)] == ["exit"]
    assert walk([zone()], [0.1 + i * 0.005 for i in range(50)]) == []  # yaqinlashdi, lekin kirmadi
    assert walk([zone(objects=["vehicle"])], path) == [] and len(walk([zone(objects=["vehicle"])], path, cls="truck")) == 1


def test_zone_debounce_and_cooldown():
    assert walk([zone()], [0.3] * 6 + [0.41, 0.39] * 10) == []         # chegarada titrash
    step = [0.3 + i * 0.03 for i in range(9)]
    twice = step + step[::-1] + step                                    # kirdi, chiqdi, yana kirdi
    assert len(walk([zone()], twice)) == 1 and len(walk([zone(cooldown_seconds=0.5)], twice)) == 2
    assert len(walk([zone()], [0.6] * 6)) == 1                         # zona ichida birinchi marta ko'rinish ham buzilish


# ---------- Qurilma shartnomasi ----------
def test_zone_and_vehicle_events_from_camera(a, b, anon, db):
    c, k = a.client("manager"), a.key("ingest")
    mk = lambda cl, cam, **kw: cl.post(f"{V}/cameras/{cam.id}/zones", json={"name": "Xavfli hudud", "polygon": SQ, "objects": ["person"], **kw})  # noqa: E731
    z = mk(c, a.cam).json()
    alien = mk(b.client(), b.cam).json()
    box = json.dumps([{"track": 7, "label": "person", "confidence": 0.91, "box": [0.5, 0.3, 0.1, 0.4]}])
    r = send(anon, k, turi="zone_breach", zona_id=z["id"], obyekt="person", trek=7, qutilar=box, ishonch="0.91", model="yolox_tiny", img=jpeg(), vaqt=at(12), matn="Odam zonaga kirdi").json()
    e = c.get(f"{V}/events/{r['id']}").json()
    assert r["muhimlik"] == "critical" and e["zone_rule"]["name"] == "Xavfli hudud" and e["track_id"] == 7 and e["object_type"] == "person"
    assert e["detections"][0]["box"] == [0.5, 0.3, 0.1, 0.4] and e["evidence_items"][0]["kind"] == "image" and not e["is_simulated"]
    # Begona tashkilot zonasi va buzuq qutilar: hodisa yoziladi, bog'lanmaydi
    r = send(anon, k, turi="zone_breach", zona_id=alien["id"], qutilar="[[", vaqt=at(12)).json()
    e = c.get(f"{V}/events/{r['id']}").json()
    assert e["zone_rule"] is None and e["detections"] == []
    v = send(anon, k, turi="vehicle_detected", obyekt="truck", matn="Yuk mashinasi aniqlandi", vaqt=at(12)).json()
    assert v["muhimlik"] == "info" and send(anon, k, turi="vehicle_detected", obyekt="truck", vaqt=at(23)).json()["muhimlik"] == "critical"
    # Modeli yo'q turlar qurilmadan qabul qilinmaydi
    assert send(anon, k, turi="ppe_violation").status_code == 422 and send(anon, k, turi="fall_detected").status_code == 422
    assert send(anon, k, obyekt="forklift").status_code == 422
    # Faqat ish vaqtidan tashqari amal qiladigan zona
    n = mk(c, a.cam, name="Tungi", schedule="after_hours").json()["id"]
    assert [send(anon, k, turi="zone_breach", zona_id=n, vaqt=at(h)).json()["muhimlik"] for h in (12, 23)] == ["info", "critical"]


def test_zone_validation_and_roles(a):
    url = f"{V}/cameras/{a.cam.id}/zones"
    ok = {"name": "Z", "polygon": SQ, "objects": ["person"]}
    assert a.client("viewer").post(url, json=ok).status_code == 403 and a.client("hr").post(url, json=ok).status_code == 403
    c = a.client("manager")
    for bad in ({"polygon": SQ[:2]}, {"polygon": [[0, 0], [2, 0], [1, 1]]}, {"polygon": [[0, 0], [0.01, 0], [0, 0.01]]}, {"objects": []}, {"objects": ["forklift"]}, {"cooldown_seconds": 1}):
        assert c.post(url, json={**ok, **bad}).status_code == 422
    z = c.post(url, json=ok).json()
    assert c.put(f"{url}/{z['id']}", json={**ok, "is_active": False}).json()["is_active"] is False
    assert c.delete(f"{url}/{z['id']}").status_code == 204 and c.get(V + "/cameras").json()[0]["zones"] == []


def test_camera_gets_its_configuration(a, b, anon):
    c = a.client()
    url = f"{V}/cameras/{a.cam.id}/zones"
    c.post(url, json={"name": "Faol", "polygon": SQ, "objects": ["person", "vehicle"]})
    c.post(url, json={"name": "O'chiq", "polygon": SQ, "objects": ["person"], "is_active": False})
    cam = c.get(V + "/cameras").json()[0]
    c.put(f"{V}/cameras/{cam['id']}", json={"code": cam["code"], "name": cam["name"], "warehouse_id": cam["warehouse_id"], "detect_vehicle": False, "min_confidence": "0.60"})
    r = anon.get(V + "/ingest/config", params={"kamera": "CAM-01"}, headers=a.key("ingest")).json()
    assert [z["name"] for z in r["zonalar"]] == ["Faol"] and r["odam"] and not r["transport"] and r["ishonch"] == 0.6
    assert anon.get(V + "/ingest/config", params={"kamera": "CAM-01"}, headers=b.key("ingest")).json()["zonalar"] == []
    assert anon.get(V + "/ingest/config", params={"kamera": "yo'q"}, headers=a.key("ingest")).status_code == 404


# ---------- Jonli oqim ----------
def push(anon, k, meta=None, frame=None):
    meta = {"t": 1.0, "boxes": [{"track": 3, "label": "person", "confidence": 0.9, "box": [0.1, 0.2, 0.1, 0.4]}], "fps": 12.5, "inference_ms": 40, "model": "yolox_tiny", "classes": ["person", "car"],
            "width": 1280, "height": 720, "source": "rtsp://192.168.1.64:554/x", **(meta or {})}
    return anon.post(V + "/ingest/live", data={"kamera": "CAM-01", "meta": json.dumps(meta)}, files={"kadr": ("k.jpg", frame, "image/jpeg")} if frame else None, headers=k)


def unpack(raw: bytes) -> tuple[dict, bytes]:
    n, j = struct.unpack(">II", raw[:8])
    return json.loads(raw[8:8 + n]), raw[8 + n:8 + n + j]


def test_live_label_only_with_real_frames(a, anon, db, monkeypatch):
    c, k = a.client("manager"), a.key("ingest")
    mode = lambda: c.get(V + "/cameras").json()[0]["mode"]  # noqa: E731
    assert mode() == "not_configured"
    anon.post(V + "/ingest/heartbeat", data={"kamera": "CAM-01", "ishlayapti": "true"}, headers=k)
    assert mode() == "connecting"                              # aloqa bor, lekin tasvir hali yo'q
    assert push(anon, k).json() == {"kuzatilmoqda": False} and mode() == "connecting"
    frame = jpeg("green")
    assert push(anon, k, frame=frame).status_code == 200 and mode() == "live"
    monkeypatch.setattr(live, "SESSION", 0.2)
    with c.stream("GET", f"{V}/cameras/{a.cam.id}/stream") as r:
        meta, img = unpack(b"".join(r.iter_bytes()))
    assert img == frame and meta["boxes"][0]["track"] == 3     # kadr va qutilar bitta paketda
    assert push(anon, k).json() == {"kuzatilmoqda": True}      # tomoshabin bor: kamera kadr yubora boshlaydi
    cam = c.get(V + "/cameras").json()[0]
    assert cam["vision"]["model"] == "yolox_tiny" and cam["last_inference_at"] and cam["vision"]["source"] == "rtsp://192.168.1.64:554/x"
    ai = {x["key"]: x for x in c.get(V + "/monitoring").json()["ai"]}
    assert ai["person"]["state"] == "running" and ai["ppe"]["state"] == "not_available" and ai["fall"]["kind"] == "demo"
    db.execute(m.Camera.__table__.update().values(last_heartbeat_at=now() - timedelta(minutes=5)))
    db.commit()
    assert mode() == "offline"


def test_live_stream_access(a, b, anon):
    k = a.key("ingest")
    assert push(anon, k, frame=b"GIF89a").status_code == 415 and push(anon, k, meta={"boxes": [{"label": "forklift", "box": [0, 0, 1, 1]}]}).status_code == 422
    url = f"{V}/cameras/{a.cam.id}/stream"
    assert anon.get(url).status_code == 401 and a.client("viewer").get(url).status_code == 403 and a.client("accountant").get(url).status_code == 403
    assert b.client().get(url).status_code == 404 and anon.get(url, headers=k).status_code == 401


# ---------- Demo muhit ----------
def test_demo_detections_come_from_real_model_output(d, db):
    """Har odam, transport va zona hodisasi: quti, trek va ishonch o'sha video kadridagi model natijasi bilan bir xil."""
    seen = set()
    for e in db.scalars(select(m.Event).where(m.Event.org_id == d.org.id)):
        t = demo_media.tracks(e.media_key)
        frame = {b[0]: b for b in t["frames"][round(float(e.media_at) * t["fps"])]}
        seen.add(e.category)
        assert db.get(m.Camera, e.camera_id).demo_media == e.media_key     # dalil shu kameraniki
        if e.is_simulated:
            assert e.ai_confidence is None and e.ai_model is None and "simulyatsiya" in e.description and e.track_id in frame
        elif e.category != "goods_movement":
            assert frame[e.track_id][1] == e.object_type and abs(frame[e.track_id][2] - float(e.ai_confidence)) < 1e-3 and e.ai_model == "yolox_tiny"
            assert {x["track"]: x["box"] for x in e.detections} == {k: b[3:7] for k, b in frame.items() if k in {x["track"] for x in e.detections}}
        if e.category == "zone_breach":
            z, b = db.get(m.CameraZone, e.zone_id), frame[e.track_id]
            assert ichidami((b[3] + b[5] / 2, b[4] + b[6] * 0.96), z.polygon)
    assert {"person_appeared", "vehicle_detected", "zone_breach", "ppe_violation", "fall_detected", "goods_movement"} <= seen
    assert {t[1] for f in demo_media.tracks("hovli")["frames"] for t in f} >= {"car", "bicycle", "person"}


def test_demo_cue_follows_edited_zone_and_is_not_forged(d, a, db):
    cam = cam_of(d, "zal")
    cues = lambda: d.get(f"{V}/demo/cameras/{cam['id']}/cues").json()["cues"]  # noqa: E731
    before = [c for c in cues() if c["type"] == "zone"]
    assert before
    url, z = f"{V}/cameras/{cam['id']}/zones", cam["zones"][0]
    d.put(f"{url}/{z['id']}", json={**z, "polygon": [[0.9, 0.0], [1, 0], [1, 0.1], [0.9, 0.1]]})       # hech kim yurmaydigan burchak
    assert [c for c in cues() if c["type"] == "zone"] == []
    play = lambda cid, s="sessiya01": d.post(V + "/demo/cue", json={"camera_id": cam["id"], "cue_id": cid, "session": s})  # noqa: E731
    assert play(before[0]["id"]).status_code == 404                                                    # endi bunday buzilish yo'q
    d.put(f"{url}/{z['id']}", json=z)
    r = play(before[0]["id"])
    assert r.status_code == 201 and r.json()["category"] == "zone_breach" and not r.json()["duplicate"] and {"key": "zal", "at": before[0]["t"]}.items() <= r.json()["media"].items()
    still = r.json()["media"]                                                                          # kichik rasm: quti aynan ko'rsatilgan kadrniki
    b = next(x for x in demo_media.tracks("zal")["frames"][still["frame"] * demo_media.tracks("zal")["fps"]] if x[0] == r.json()["track_id"])
    assert still["boxes"][0]["box"] == b[3:7] and abs(still["frame"] - still["at"]) <= 1
    assert play(before[0]["id"]).json()["duplicate"] and not play(before[0]["id"], "sessiya02").json()["duplicate"]
    c = a.client()
    assert c.post(V + "/demo/cue", json={"camera_id": str(a.cam.id), "cue_id": "zone-1-1-1", "session": "sessiya01"}).status_code == 403
    assert c.get(V + "/demo/media/zal/video.webm").status_code == 403 and c.post(V + "/demo/reset").status_code == 403
    assert c.post(V + "/demo/event", json={"scenario": "fall"}).status_code == 403


def test_demo_confidence_setting_filters_tracks(d):
    cam = cam_of(d, "hovli")
    body = {k: cam[k] for k in ("code", "name", "zone", "zone_type", "warehouse_id", "detect_person")}
    n = lambda: d.get(f"{V}/demo/cameras/{cam['id']}/cues").json()  # noqa: E731
    everything = n()
    d.put(f"{V}/cameras/{cam['id']}", json={**body, "detect_vehicle": False, "min_confidence": "0.50"})
    assert not [c for c in n()["cues"] if c["object"] in ("car", "bicycle")] and [c for c in everything["cues"] if c["object"] == "car"]
    d.put(f"{V}/cameras/{cam['id']}", json={**body, "detect_vehicle": True, "min_confidence": "0.94"})
    assert 0 < len(n()["tracks"]) < len(everything["tracks"])


def test_demo_media_files(d):
    r = d.get(V + "/demo/media/zal/video.webm", headers={"Range": "bytes=0-99"})
    assert r.status_code == 206 and r.headers["content-type"] == "video/webm"
    assert d.get(V + "/demo/media/zal/3.jpg").headers["content-type"] == "image/jpeg"
    for bad in ("zal/..%2f..%2fcli.py", "zal/9999.jpg", "../x/video.webm", "yoq/video.webm", "zal/x.txt"):
        assert d.get(f"{V}/demo/media/{bad}").status_code == 404


def test_simulated_events_are_labelled(d):
    for s, cat, sev in (("ppe_helmet", "ppe_violation", "warning"), ("ppe_vest", "ppe_violation", "warning"), ("ppe_gear", "ppe_violation", "warning"), ("fall", "fall_detected", "critical"), ("posture", "fall_detected", "critical")):
        e = d.post(V + "/demo/event", json={"scenario": s}).json()
        assert (e["category"], e["severity"], e["is_simulated"], e["confidence"]) == (cat, sev, True, None) and e["description"].startswith("DEMO — simulyatsiya")


def test_demo_reset_restores_and_touches_nobody_else(d, a, anon, db):
    send(anon, a.key("ingest"), vaqt=at(23))
    count = lambda: {t.__tablename__: db.scalar(select(func.count()).select_from(t).where(t.org_id == d.org.id)) for t in (m.Event, m.Alert, m.Employee, m.InventoryDocument, m.CameraZone, m.PayrollPeriod)}  # noqa: E731
    first, eid = count(), d.get(V + "/events").json()["items"][0]["id"]
    d.post(f"{V}/events/{eid}/status", json={"status": "under_review", "version": d.get(f"{V}/events/{eid}").json()["version"]})
    d.post(V + "/demo/event", json={"scenario": "fall"})
    assert d.get(f"{V}/events/{eid}").json()["status"] == "under_review" and count() != first      # tiklanguncha saqlanadi
    logs = db.scalar(select(func.count()).select_from(m.AuditLog))
    assert d.post(V + "/demo/reset").json() == {"ok": True}
    db.expire_all()
    assert count() == first and d.get(f"{V}/events/{eid}").status_code == 404
    assert db.scalar(select(func.count()).select_from(m.AuditLog)) == logs + 1                       # audit o'chmaydi
    assert db.scalar(select(func.count()).select_from(m.Event).where(m.Event.org_id == a.org.id)) == 1


def test_no_real_camera_in_demo_and_no_demo_fields_in_real(d, a):
    assert d.post(V + "/cameras", json={"code": "R", "name": "Haqiqiy"}).status_code == 409
    c = a.client()
    r = c.post(V + "/cameras", json={"code": "R", "name": "R", "source": "demo", "demo_media": "zal"}).json()
    assert r["source"] == "real" and r["media"] is None and r["mode"] == "not_configured"


# ---------- Ko'rsatkichlar mosligi ----------
def test_counters_agree_everywhere(d, db):
    mon, dash = d.get(V + "/monitoring").json(), d.get(V + "/dashboard").json()
    day = [e for p in range(1, 8) for e in d.get(V + "/events", params={"scope": "all", "page": p, "date_from": dash["generated_at"][:10], "date_to": dash["generated_at"][:10]}).json()["items"]]
    n = lambda *cats: sum(e["category"] in cats for e in day)  # noqa: E731
    i = mon["insights"]
    assert (i["zone"]["value"], i["vehicles"]["value"], i["safety"]["value"]) == (n("zone_breach"), n("vehicle_detected"), n("ppe_violation", "fall_detected"))
    assert dash["surveillance"] == {"people": i["people"]["value"], "vehicles": i["vehicles"]["value"], "zone": i["zone"]["value"], "safety": i["safety"]["value"]}
    assert all(sum(i[k]["hours"]) == i[k]["value"] for k in ("people", "zone", "vehicles", "safety"))
    opened = sum(d.get(V + "/events", params={"status": s}).json()["total"] for s in ("new", "under_review"))
    assert i["open_incidents"]["value"] == dash["incidents"]["unresolved"] == opened
    eid = next(e["id"] for e in d.get(V + "/events", params={"status": "new"}).json()["items"])
    d.post(f"{V}/events/{eid}/status", json={"status": "resolved", "version": d.get(f"{V}/events/{eid}").json()["version"]})
    assert d.get(V + "/monitoring").json()["insights"]["open_incidents"]["value"] == d.get(V + "/dashboard").json()["incidents"]["unresolved"] == opened - 1
    assert {"decision", "check_in"} <= {x["kind"] for x in d.get(V + "/dashboard").json()["timeline"]}


# ---------- Bildirishnomalar ----------
def test_alert_center_read_state_is_personal_and_respects_roles(a, anon):
    k = a.key("ingest")
    send(anon, k, key="1", vaqt=at(23))
    send(anon, k, key="2", vaqt=at(12))                                             # oddiy harakat: jurnalda bor, bildirishnoma yo'q
    send(anon, k, key="3", turi="vehicle_detected", obyekt="car", vaqt=at(12))      # sozlamada yoqilgan
    man, own, acc = a.client("manager"), a.client(), a.client("accountant")
    box = lambda c, **p: c.get(V + "/alerts", params=p).json()  # noqa: E731
    assert box(man)["unread"] == 2 and {x["kind"] for x in box(man)["items"]} == {"person", "vehicle"} and box(acc)["total"] == 0
    first = box(man)["items"][0]["id"]
    assert man.post(V + "/alerts/read", json={"ids": [first]}).json()["unread"] == 1 and box(own)["unread"] == 2
    assert box(man, unread=True)["total"] == 1 and box(man, kind="vehicle")["total"] == 1
    assert acc.post(V + "/alerts/read", json={"all": True}).json()["unread"] == 0 and box(own)["unread"] == 2
    assert man.post(V + "/alerts/read", json={"all": True}).json()["unread"] == 0


# ---------- Arxiv, solishtirish, hisobot ----------
def test_archive_lists_only_events_with_own_evidence(a, anon, d):
    k, c = a.key("ingest"), a.client("manager")
    ev = send(anon, k, img=jpeg(), vaqt=at(12)).json()["id"]
    send(anon, k, vaqt=at(13))
    r = c.get(V + "/archive").json()
    assert [x["id"] for x in r["items"]] == [ev] and c.get(f"{V}/events/{ev}/evidence/{r['items'][0]['files'][0]['id']}").content == jpeg()
    assert c.get(V + "/archive", params={"kind": "video"}).json()["total"] == 0 and a.client("viewer").get(V + "/archive").status_code == 403
    assert d.get(V + "/archive").json()["items"][0]["media"]["key"] in ("zal", "yolak", "hovli", "koridor")


def test_reconciliation_page_shows_all_outcomes(d, a):
    r = d.get(V + "/reconciliation").json()
    assert r["source"] == "demo" and {"matched", "mismatch", "no_document"} <= set(r["counts"]) and r["unmatched_total"] >= 1
    bad = next(x for x in r["items"] if x["recon_status"] == "mismatch" and x["candidate"])
    assert bad["candidate"]["criteria"]["quantity"] == "mismatch" and float(bad["candidate"]["quantity"]) != float(bad["quantity"])
    assert any(x["candidate"] and x["candidate"]["criteria"]["employee"] == "mismatch" for x in r["items"])
    assert a.client().get(V + "/reconciliation").json()["source"] == "not_configured" and a.client("hr").get(V + "/reconciliation").status_code == 403


def test_reports_export(d, a, anon):
    for url, n in (("events.xlsx", 13), ("events.xlsx?scope=incidents", 13), ("reconciliation.xlsx", 11)):
        r = d.get(f"{V}/reports/{url}")
        ws = load_workbook(BytesIO(r.content)).active
        text = " ".join(str(c.value) for row in ws.iter_rows() for c in row)
        assert r.status_code == 200 and "DEMO" in text and ws.max_row > 5 and ws.max_column == n
    assert "Simulyatsiya" in " ".join(str(c.value) for row in load_workbook(BytesIO(d.get(V + "/reports/events.xlsx").content)).active.iter_rows() for c in row)
    assert a.client("accountant").get(V + "/reports/events.xlsx").status_code == 403


def test_warehouse_overview(d):
    w = d.get(V + "/warehouses/overview").json()
    assert {x["code"] for x in w} == {"A", "B"} and sum(x["cameras"] for x in w) == 4 and any(z["restricted"] for x in w for z in x["zones"]) and World and uuid

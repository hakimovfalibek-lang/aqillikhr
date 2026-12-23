"""Arxivdan yuklab olish: ruxsat, audit, fayl nomi, ZIP oralig'i, MP4 ga o'tkazish."""
import io
import struct
import zipfile
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from conftest import at, jpeg, send
from sqlalchemy import select

from app import models as m
from app.services import storage, video
from app.services.demo_media import ROOT as MEDIA

V = "/api/v1"
MP4 = bytes.fromhex("0000001866747970") + b"mp42" + b"\0" * 12 + b"\0\0\0\x6cmoov\0\0\0\x64mvhd" + b"\0" * 12 + struct.pack(">II", 1000, 9800) + b"\0" * 300


@pytest.fixture
def w(a, anon):
    """Ikki hodisa: birida rasm + klip, birida faqat rasm."""
    key = a.key("ingest")
    a.cam.name = "Yuklash \"hovlisi\" №2/../x"        # fayl nomi va sarlavha buzilmasin
    a.db.commit()
    a.e1 = send(anon, key, vaqt=at(23, 10).isoformat(), img=jpeg("red")).json()["id"]
    a.e2 = send(anon, key, vaqt=at(23, 40).isoformat(), img=jpeg("blue")).json()["id"]
    assert anon.post(f"{V}/ingest/events/{a.e1}/video", files={"video": ("k.mp4", MP4, "video/mp4")}, headers=key).status_code == 201
    a.vid = a.db.scalars(select(m.EventEvidence).where(m.EventEvidence.kind == "video")).one()
    return a


def test_download_name_headers_and_audit(w):
    c = w.client("manager")
    r = c.get(f"{V}/archive/{w.vid.id}/download")
    name = f'Yuklash-hovlisi-2-x_{at(23, 10):%Y-%m-%d}_23-10-00.mp4'
    assert r.status_code == 200 and r.content == MP4 and r.headers["content-type"] == "video/mp4"
    assert r.headers["content-disposition"] == f'attachment; filename="{name}"' and r.headers["content-length"] == str(len(MP4)) and "no-store" in r.headers["cache-control"]
    log = w.db.scalars(select(m.AuditLog).where(m.AuditLog.action == "evidence.download")).one()
    assert log.user_id == w.users["manager"].id and log.entity_id == str(w.vid.id) and log.changes["fayl"] == name
    c.get(f"{V}/archive/{w.vid.id}/download")
    assert len(list(w.db.scalars(select(m.AuditLog).where(m.AuditLog.action == "evidence.download")))) == 2      # har bir yuklash alohida yoziladi
    assert w.vid.duration == Decimal("9.8")
    x = next(i for i in c.get(V + "/archive").json()["items"] if i["id"] == w.e1)
    assert {f["kind"]: (f["size"], f["duration"]) for f in x["files"]}["video"] == (len(MP4), "9.8")
    assert c.get(f"{V}/archive/events/{w.e1}/download").content == MP4 and c.get(f"{V}/archive/events/{w.e2}/download").content == jpeg("blue")


def test_download_permissions_tenancy_and_missing_files(w, b, anon):
    u = f"{V}/archive/{w.vid.id}/download"
    rng = {"camera_id": str(w.cam.id), "start": at(0).isoformat(), "end": (at(23, 59)).isoformat()}
    for role in ("hr", "accountant", "viewer"):
        c = w.client(role)
        assert [c.get(x, params=p).status_code for x, p in ((u, None), (f"{V}/archive/events/{w.e1}/download", None), (V + "/archive/range", rng), (V + "/archive/range/download", rng))] == [403] * 4, role
    assert anon.get(u).status_code == 401
    o = b.client("owner")
    assert [o.get(x, params=p).status_code for x, p in ((u, None), (f"{V}/archive/events/{w.e1}/download", None), (V + "/archive/range/download", rng))] == [404] * 3
    c = w.client("owner")
    storage.remove(w.vid.path)
    assert c.get(u).status_code == 404
    w.vid.purged_at = datetime.now(at(1).tzinfo)
    w.db.commit()
    assert c.get(u).json()["error"]["message"] == "Dalil topilmadi yoki saqlash muddati tugagan."
    assert not w.db.scalars(select(m.AuditLog).where(m.AuditLog.action == "evidence.download")).all()


def test_range_download_is_a_streamed_zip(w):
    c = w.client("director")
    q = lambda a, b, **k: {"camera_id": str(w.cam.id), "start": a.isoformat(), "end": b.isoformat(), **k}  # noqa: E731
    info = c.get(V + "/archive/range", params=q(at(23), at(23, 59))).json()
    assert info["files"] == 3 and info["allowed"] and info["size"] == len(MP4) + len(jpeg("red")) + len(jpeg("blue"))
    r = c.get(V + "/archive/range/download", params=q(at(23), at(23, 59)))
    assert r.headers["content-type"] == "application/zip" and ".zip" in r.headers["content-disposition"]
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert z.testzip() is None and len(z.namelist()) == 3 and all("/" not in n and ".." not in n for n in z.namelist())
    assert sorted(z.read(n) for n in z.namelist()) == sorted([MP4, jpeg("red"), jpeg("blue")])
    assert c.get(V + "/archive/range", params=q(at(23), at(23, 30), kind="image")).json()["files"] == 1
    assert c.get(V + "/archive/range/download", params=q(at(5), at(6))).status_code == 404
    for a, b in ((at(23), at(22)), (at(1, 0, 60), at(1))):
        assert c.get(V + "/archive/range/download", params=q(a, b)).status_code == 422
    log = w.db.scalars(select(m.AuditLog).where(m.AuditLog.action == "evidence.download")).one()
    assert log.entity_type == "camera" and "3 ta fayl" in log.summary


@pytest.mark.skipif(not video.ffmpeg(), reason="ffmpeg yo'q")
def test_webm_can_be_downloaded_as_mp4(w, anon, monkeypatch):
    src = min(Path(MEDIA).glob("*/video.webm"), key=lambda p: p.stat().st_size).read_bytes()
    assert anon.post(f"{V}/ingest/events/{w.e2}/video", files={"video": ("k.webm", src, "video/webm")}, headers=w.key("ingest")).status_code == 201
    x = w.db.scalars(select(m.EventEvidence).where(m.EventEvidence.mime == "video/webm")).one()
    c, u = w.client("owner"), f"{V}/archive/{x.id}/download"
    r = c.get(u)
    assert r.content == src and r.headers["content-disposition"].endswith('.webm"') and x.duration > 5
    r = c.get(u + "?format=mp4")
    assert r.headers["content-type"] == "video/mp4" and r.content[4:8] == b"ftyp" and r.headers["content-disposition"].endswith('.mp4"')
    video.ffmpeg.cache_clear()
    monkeypatch.setattr(video.shutil, "which", lambda _: None)          # ffmpeg o'rnatilmagan server
    r = c.get(u + "?format=mp4")
    assert r.status_code == 200 and r.content == src and r.headers["content-type"] == "video/webm"
    monkeypatch.undo()
    video.ffmpeg.cache_clear()


def test_demo_event_clip_is_cut_from_the_demo_video_and_labelled(d, db):
    e = db.scalars(select(m.Event).where(m.Event.org_id == d.org.id, m.Event.media_key.is_not(None)).order_by(m.Event.number.desc())).first()
    r = d.get(f"{V}/archive/events/{e.id}/download")
    assert r.status_code == 200 and 'filename="DEMO_' in r.headers["content-disposition"]
    if video.ffmpeg():
        f = Path(storage.root()) / "demo-sinov.mp4"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(r.content)
        assert r.headers["content-type"] == "video/mp4" and Decimal(4) < video.duration(f) <= Decimal(11)
    item = d.get(V + "/archive").json()["items"][0]
    assert item["files"][0]["size"] is None and item["source"] == "demo"


def test_mp4_clip_duration_unknown_is_not_guessed(tmp_path):
    f = tmp_path / "x.mp4"
    f.write_bytes(bytes.fromhex("0000001866747970") + b"mp42" + b"\0" * 64)
    assert video.duration(f) is None
    assert timedelta(seconds=float(Decimal("9.8"))) > timedelta(seconds=9)

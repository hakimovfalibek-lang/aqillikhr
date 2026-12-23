"""Haqiqiy modellar bilan. Ishga tushirish: FACE_SAMPLES=<papka> (real1.jpg, real2.jpg — bir odam; other.jpg — boshqa odam; spoof*.jpg — ekran/qog'oz).
Namunalar repoga kiritilmagan (biometrik ma'lumot)."""
import os
from pathlib import Path

import pytest
from sqlalchemy import select

from app import models as m
from app.config import BASE_DIR
from app.services import faceid

SAMPLES = Path(os.environ.get("FACE_SAMPLES", "/nonexistent"))
pytestmark = pytest.mark.skipif(not (SAMPLES / "real1.jpg").is_file(), reason="FACE_SAMPLES berilmagan")
V = "/api/v1"


@pytest.fixture
def provider():
    from app.services.faceid.local import LocalProvider
    p = LocalProvider(BASE_DIR / "models")
    assert p.has_liveness, "python -m app.cli faceid-models"
    faceid.set_provider(p)
    yield p
    faceid.set_provider(None, "off")


def post(c, path, *names):
    return c.post(V + path, files=[("frames", (n, (SAMPLES / n).read_bytes(), "image/jpeg")) for n in names])


def test_end_to_end_with_real_models(a, db, provider):
    c = a.client("hr")
    assert c.get(V + "/face/status").json()["liveness"] is True
    c.post(f"{V}/face/consent/{a.emp.id}", json={"document_ref": "Sinov roziligi"})
    for spoof in sorted(p.name for p in SAMPLES.glob("spoof*.jpg")):
        assert post(c, f"/face/enroll/{a.emp.id}", spoof).json()["error"]["code"] == "spoof_suspected"
    assert post(c, f"/face/enroll/{a.emp.id}", "real1.jpg").status_code == 201
    assert post(c, "/face/check", "other.jpg").json()["outcome"] == "no_match"
    for spoof in SAMPLES.glob("spoof*.jpg"):
        r = post(c, "/face/check", spoof.name).json()
        assert r["outcome"] == "spoof_suspected" and r["liveness"] < 0.5
    assert db.scalar(select(m.AttendanceRecord.id)) is None
    r = post(c, "/face/check", "real2.jpg").json()  # o'sha odamning boshqa surati
    assert r["outcome"] == "accepted_pending" and r["liveness"] > 0.8 and r["employee"] == "Alisher Karimov"
    assert db.scalars(select(m.AttendanceRecord.verification)).one() == "pending"   # surat fayli ham shu yerdan o'tadi

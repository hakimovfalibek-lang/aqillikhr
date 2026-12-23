import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_tmp = tempfile.mkdtemp(prefix="aqillik-test-")
TEST_DB = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://aqillik:aqillik_dev@127.0.0.1:5433/aqillik_test")
assert TEST_DB.rsplit("/", 1)[-1].startswith("aqillik_test"), "Testlar faqat aqillik_test* bazasida ishlaydi (jadval tozalanadi)"
os.environ.update(DATABASE_URL=TEST_DB, STORAGE_DIR=_tmp, FRONTEND_DIST=_tmp + "/none", ENVIRONMENT="test", FACEID_PROVIDER="off",
                  BIOMETRIC_KEY="MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTIzNDU2Nzg5MDE=", PUBLIC_URL="https://hr.example.uz", INGEST_RATE_PER_MINUTE="100000")

import io  # noqa: E402
from datetime import datetime, time, timedelta  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import models as m  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.orgsettings import OrgSettings  # noqa: E402
from app.security import hash_password, limiter, new_token, sha256  # noqa: E402
from app.timeutil import TASHKENT, today  # noqa: E402

PASSWORD = "Sinov-parol-123"
_HASH = hash_password(PASSWORD)


@pytest.fixture(scope="session", autouse=True)
def schema():
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, check=True, env=os.environ.copy())


@pytest.fixture(autouse=True)
def clean(schema):
    limiter.reset()
    with engine.begin() as c:
        c.execute(text("TRUNCATE " + ", ".join(t.name for t in Base.metadata.sorted_tables) + " RESTART IDENTITY CASCADE"))
    yield


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s


class World:
    """Bitta tashkilot: ombor, smena, xodim va har rol uchun foydalanuvchi."""

    def __init__(self, db, slug: str, is_demo: bool = False):
        self.db, self.slug = db, slug
        self.org = m.Organization(name=f"Tashkilot {slug}", slug=slug, is_demo=is_demo, settings=OrgSettings(alert_pause_seconds=0).model_dump(mode="json"))   # takror pauzasi test_alerts.py da alohida tekshiriladi
        db.add(self.org)
        db.flush()
        self.users = {}
        for role in m.ROLES:
            u = m.User(email=f"{role}@{slug}.uz", full_name=f"{role.title()} {slug}", password_hash=_HASH)
            db.add(u)
            db.flush()
            db.add(m.Membership(org_id=self.org.id, user_id=u.id, role=role))
            self.users[role] = u
        self.wh = m.Warehouse(org_id=self.org.id, code="A", name="Ombor A", work_start=time(8), work_end=time(19), work_days=[1, 2, 3, 4, 5, 6, 7])
        self.shift = m.Shift(org_id=self.org.id, name="Kunduz", start_time=time(8), end_time=time(17), break_minutes=60, grace_minutes=10, work_days=[1, 2, 3, 4, 5, 6, 7])
        db.add_all([self.wh, self.shift])
        db.flush()
        self.emp = m.Employee(org_id=self.org.id, code="X-1", full_name="Alisher Karimov", position="Omborchi", warehouse_id=self.wh.id, shift_id=self.shift.id)
        self.cam = m.Camera(org_id=self.org.id, code="CAM-01", name="Ombor A kamera", zone="Yo‘lak", warehouse_id=self.wh.id)
        db.add_all([self.emp, self.cam])
        db.flush()
        db.add(m.EmployeeRate(org_id=self.org.id, employee_id=self.emp.id, effective_from=today() - timedelta(days=400), daily_rate=224000))
        db.commit()

    def key(self, scope: str) -> dict:
        raw = new_token()
        self.db.add(m.ApiKey(org_id=self.org.id, name=scope, scope=scope, prefix=raw[:8], key_hash=sha256(raw)))
        self.db.commit()
        return {"X-API-Key": raw}

    def client(self, role: str = "owner") -> TestClient:
        c = TestClient(app, base_url="http://testserver", raise_server_exceptions=False)
        r = c.post("/api/v1/auth/login", json={"email": f"{role}@{self.slug}.uz", "password": PASSWORD})
        assert r.status_code == 200, r.text
        c.headers["X-CSRF-Token"] = r.json()["csrf_token"]
        return c


@pytest.fixture
def a(db):
    return World(db, "alfa")


@pytest.fixture
def b(db):
    return World(db, "beta")


@pytest.fixture
def anon():
    return TestClient(app, raise_server_exceptions=False)


def jpeg(color: str = "navy", size=(64, 48)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, "JPEG")
    return out.getvalue()


def at(h: int, mi: int = 0, days_ago: int = 1) -> datetime:
    return datetime.combine(today() - timedelta(days=days_ago), time(h, mi), tzinfo=TASHKENT)


def send(client, headers, *, key=None, img=None, **form):
    form = {"kamera": "CAM-01", "matn": "Odam paydo bo'ldi (1 kishi)", **{k: str(v) for k, v in form.items()}}
    files = {"rasm": ("kadr.jpg", img, "image/jpeg")} if img else None
    return client.post("/api/v1/ingest/events", data=form, files=files, headers={**headers, **({"Idempotency-Key": key} if key else {})})


@pytest.fixture
def d(db):
    """Demo tashkilot (haqiqiy video natijalari bilan)."""
    from app.services import demo
    org = m.Organization(name="Demo", slug="demo", is_demo=True)
    u = m.User(email="owner@demo.uz", full_name="Demo Ega", password_hash=_HASH)
    db.add_all([org, u])
    db.flush()
    db.add(m.Membership(org_id=org.id, user_id=u.id, role="owner"))
    demo.seed(db, org, u)
    db.commit()
    c = TestClient(app, raise_server_exceptions=False)
    c.headers["X-CSRF-Token"] = c.post("/api/v1/auth/login", json={"email": "owner@demo.uz", "password": PASSWORD}).json()["csrf_token"]
    c.org, c.user = org, u
    return c

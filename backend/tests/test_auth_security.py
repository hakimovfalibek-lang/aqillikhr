import inspect
import re
import uuid

import pytest
from conftest import PASSWORD, World, at, jpeg, send
from sqlalchemy import func, select, text

from app import models as m
from app.services import storage
from app.db import engine
from app.main import app
from app.permissions import ROLE_PERMISSIONS

V = "/api/v1"


def test_login_logout_and_cookie_flags(a, anon):
    r = anon.post(V + "/auth/login", json={"email": "OWNER@alfa.uz", "password": PASSWORD})
    ck = r.headers["set-cookie"].lower()
    assert r.status_code == 200 and "httponly" in ck and "samesite=lax" in ck
    assert "password" not in r.text.replace("must_change_password", "")
    assert anon.get(V + "/auth/me").json()["role"] == "owner"
    anon.headers["X-CSRF-Token"] = r.json()["csrf_token"]
    token = anon.cookies["aq_session"]
    assert anon.post(V + "/auth/logout").status_code == 204
    anon.cookies.set("aq_session", token)
    assert anon.get(V + "/auth/me").status_code == 401  # server tomonda bekor qilingan


def test_session_token_not_stored_in_plain(a, db):
    c = a.client()
    tok = c.cookies["aq_session"]
    assert db.get(m.UserSession, tok) is None and db.scalar(select(m.UserSession.token_hash))


def test_bad_credentials_same_answer_and_lockout(a, anon):
    r1 = anon.post(V + "/auth/login", json={"email": "owner@alfa.uz", "password": "xato"})
    r2 = anon.post(V + "/auth/login", json={"email": "yoq@alfa.uz", "password": "xato"})
    assert r1.status_code == r2.status_code == 401 and r1.json() == r2.json()
    for _ in range(4):
        anon.post(V + "/auth/login", json={"email": "owner@alfa.uz", "password": "xato"})
    assert anon.post(V + "/auth/login", json={"email": "owner@alfa.uz", "password": PASSWORD}).status_code == 429


def test_parallel_guesses_cannot_beat_the_limit(a, anon):
    from concurrent.futures import ThreadPoolExecutor
    go = lambda i: anon.post(V + "/auth/login", json={"email": "manager@alfa.uz", "password": f"taxmin-{i}"}).status_code  # noqa: E731
    with ThreadPoolExecutor(20) as ex:
        res = list(ex.map(go, range(30)))
    assert res.count(401) <= 5 and set(res) <= {401, 429}
    c = anon.post(V + "/auth/login", json={"email": "hr@alfa.uz", "password": PASSWORD})     # boshqa hisob bloklanmaydi, muvaffaqiyatli kirish urinish bo'lib qolmaydi
    assert c.status_code == 200 and a.db.scalar(select(func.count()).select_from(m.LoginAttempt).where(m.LoginAttempt.key == "email:hr@alfa.uz")) == 0


def test_chunked_upload_without_length_is_cut():
    """Uzunligi aytilmagan so'rov ham chegarada to'xtaydi: qolgan qismi o'qilmaydi va diskka tushmaydi."""
    import asyncio

    from starlette.exceptions import HTTPException

    from app.main import BodyLimit
    read = 0

    async def receive():
        nonlocal read
        read += 1
        return {"type": "http.request", "body": b"x" * 1000, "more_body": True}

    async def reads_all(scope, receive, send):
        while (await receive())["more_body"]:
            pass
    with pytest.raises(HTTPException) as e:
        asyncio.run(BodyLimit(reads_all, limit=10_000)({"type": "http"}, receive, None))
    assert e.value.status_code == 413 and read == 11


def test_csrf_required(a):
    c = a.client()
    del c.headers["X-CSRF-Token"]
    assert c.post(V + "/warehouses", json={}).json()["error"]["code"] == "csrf"
    assert c.post(V + "/warehouses", json={}, headers={"X-CSRF-Token": "ʻxato".encode()}).status_code == 403


def test_disabled_user_loses_session(a, db):
    c = a.client("manager")
    a.users["manager"].is_active = False
    db.commit()
    assert c.get(V + "/auth/me").status_code == 401


def test_temporary_password_must_be_changed(a, anon):
    owner = a.client()
    r = owner.post(V + "/users", json={"email": "yangi@alfa.uz", "full_name": "Yangi", "role": "hr"})
    tmp = r.json()["temporary_password"]
    r = anon.post(V + "/auth/login", json={"email": "yangi@alfa.uz", "password": tmp})
    anon.headers["X-CSRF-Token"] = r.json()["csrf_token"]
    assert anon.get(V + "/employees").json()["error"]["code"] == "password_change_required"
    assert anon.post(V + "/auth/password", json={"current_password": tmp, "new_password": "qisqa"}).status_code == 422
    assert anon.post(V + "/auth/password", json={"current_password": tmp, "new_password": "Yangi-parol-2026"}).status_code == 200
    assert anon.get(V + "/employees").status_code == 200


# ---------- RBAC ----------
def routes():
    for path, ops in app.openapi()["paths"].items():
        for method in ops:
            if path.startswith(V):
                yield method.upper(), path


PUBLIC = {("POST", V + "/auth/login")}


def test_every_route_requires_authentication(anon, a):
    n = 0
    for method, path in routes():
        if (method, path) in PUBLIC:
            continue
        url = re.sub(r"\{ext\}", "pdf", path)
        url = re.sub(r"\{[^}]+\}", str(uuid.uuid4()), url)
        r = anon.request(method, url)
        # 422 — faqat kalit tekshiruvidan oldin forma tekshirilsa; bunda ham ma'lumot chiqmaydi
        assert r.status_code == 401, f"{method} {path} → {r.status_code}"
        n += 1
    assert n > 80


@pytest.mark.parametrize("role,method,path", [
    ("viewer", "POST", "/employees"), ("viewer", "GET", "/payroll/periods"), ("viewer", "GET", "/audit-logs"), ("viewer", "GET", "/users"),
    ("manager", "GET", "/payroll/periods"), ("manager", "POST", "/integrations/keys"), ("manager", "PUT", "/organization"),
    ("hr", "GET", "/events"), ("hr", "GET", "/payroll/periods"), ("hr", "GET", "/integrations"),
    ("accountant", "GET", "/events"), ("accountant", "POST", "/attendance/clock"), ("accountant", "GET", "/cameras"),
])
def test_forbidden_by_role(a, role, method, path):
    assert a.client(role).request(method, V + path, json={}).status_code in (403, 422)
    r = a.client(role).request(method, V + path)
    assert r.status_code in (403, 422)
    if method == "GET":
        assert r.status_code == 403


def test_salary_hidden_without_permission(a):
    assert "hourly_rate" in a.client("hr").get(V + "/employees").json()[0]
    for role in ("manager", "viewer"):
        c = a.client(role)
        assert "28000" not in c.get(V + "/employees").text and "28000" not in c.get(f"{V}/employees/{a.emp.id}").text


def test_privilege_escalation_blocked(a):
    d, uid = a.client("director"), {k: str(u.id) for k, u in a.users.items()}
    assert d.post(V + "/users", json={"email": "x@alfa.uz", "full_name": "X", "role": "owner"}).status_code == 403
    assert d.patch(f"{V}/users/{uid['owner']}", json={"role": "viewer"}).status_code == 403
    assert d.post(f"{V}/users/{uid['owner']}/reset-password").status_code == 403
    assert d.patch(f"{V}/users/{uid['director']}", json={"role": "owner"}).status_code == 409
    assert d.patch(f"{V}/users/{uid['viewer']}", json={"role": "owner"}).status_code == 403
    assert a.client("manager").patch(f"{V}/users/{uid['viewer']}", json={"role": "manager"}).status_code == 403
    # Brauzer yuborgan rolga ishonilmaydi
    v = a.client("viewer")
    v.headers["X-Role"] = "owner"
    assert v.get(V + "/users", params={"role": "owner"}).status_code == 403


def test_owner_role_change_kills_sessions(a):
    c = a.client("manager")
    assert a.client().patch(f"{V}/users/{a.users['manager'].id}", json={"role": "viewer"}).status_code == 200
    assert c.get(V + "/auth/me").status_code == 401


# ---------- Tenant ajratish ----------
def test_cross_tenant_everything_is_404(a, b, db):
    bo, ing = b.client(), b.key("ingest")
    ev = send(bo, ing, img=jpeg(), vaqt=at(23)).json()["id"]
    detail = bo.get(f"{V}/events/{ev}").json()
    doc = bo.post(V + "/documents", json={"doc_type": "outgoing", "number": "1", "doc_date": at(12).isoformat(), "warehouse_id": str(b.wh.id), "lines": [{"product_name": "Q", "quantity": 1}]}).json()["id"]
    att = bo.post(V + "/attendance", json={"employee_id": str(b.emp.id), "check_in_at": at(8).isoformat(), "check_out_at": at(17).isoformat(), "reason": "Sinov yozuvi"}).json()["id"]
    per = bo.post(V + "/payroll/periods", json={"name": "P1", "start_date": str(at(8).date()), "end_date": str(at(8).date())}).json()["id"]
    key = bo.post(V + "/integrations/keys", json={"name": "kalit", "scope": "bot"}).json()["id"]
    zone = bo.post(f"{V}/cameras/{b.cam.id}/zones", json={"name": "Z", "polygon": [[0, 0], [1, 0], [1, 1]], "objects": ["person"]}).json()["id"]
    ids = {"zid": zone, "eid": ev, "vid": detail["evidence_items"][0]["id"], "did": doc, "aid": att, "pid": per, "kid": key, "cid": str(b.cam.id), "wid": str(b.wh.id), "sid": str(b.shift.id),
           "uid": str(b.users["viewer"].id), "rid": str(uuid.uuid4()), "nid": str(uuid.uuid4()), "ext": "pdf"}
    bodies = {"note": "Izoh matni", "version": 1, "status": "under_review", "user_id": None, "document_id": None, "verification": "verified", "reason": "Sababi bor",
              "check_in_at": at(8).isoformat(), "check_out_at": at(17).isoformat(), "code": "Z", "name": "Zed", "full_name": "Zed", "work_start": "08:00", "work_end": "18:00",
              "start_time": "08:00", "end_time": "18:00", "break_minutes": 0, "grace_minutes": 0, "work_days": [1], "role": "viewer", "hourly_rate": 1, "effective_from": "2027-01-01",
              "employee_id": str(b.emp.id), "kind": "bonus", "amount": 5, "document_ref": "Rozilik 1", "action": "in", "polygon": [[0, 0], [1, 0], [1, 1]], "objects": ["person"]}
    ao, tried = a.client(), 0
    before = snapshot(b.org.id)
    for method, path in routes():
        if "{" not in path or path.startswith((V + "/bot", V + "/ingest", V + "/demo", V + "/finance")):   # haqiqiy tashkilotda butunlay 403: test_surveillance.py, test_finance.py
            continue
        pid = dict(ids)
        if path.startswith((V + "/employees", V + "/face")):
            pid["eid"] = str(b.emp.id)
        url = re.sub(r"\{(\w+)\}", lambda g: pid[g[1]], path)
        body = dict(bodies)
        if "/documents/" in path:
            body["status"] = "cancelled"
        if "/employees/" in path:
            body["status"] = "active"
        kw = {"files": {"frames": ("a.jpg", jpeg(), "image/jpeg")}} if path.endswith("/enroll/{eid}") else {"json": body} if method not in ("GET", "DELETE") else {}
        r = ao.request(method, url, **kw)
        assert r.status_code == 404, f"{method} {path} → {r.status_code} {r.text[:200]}"
        tried += 1
    assert tried >= 35 and snapshot(b.org.id) == before


def snapshot(org_id) -> dict:
    with engine.connect() as c:
        return {t: c.execute(text(f"SELECT md5(coalesce(string_agg(x::text, '' ORDER BY x::text), '')) FROM {t} x WHERE org_id = :o"), {"o": org_id}).scalar()
                for t in ("camera_zones", "events", "event_history", "inventory_documents", "attendance_records", "payroll_periods", "payroll_records", "api_keys", "cameras", "warehouses", "shifts", "employees", "employee_rates", "memberships")}


def test_foreign_references_rejected(a, b):
    c = a.client()
    assert c.post(V + "/employees", json={"code": "Q", "full_name": "Q", "warehouse_id": str(b.wh.id)}).status_code == 404
    assert c.post(V + "/employees", json={"code": "Q", "full_name": "Q", "shift_id": str(b.shift.id)}).status_code == 404
    assert c.post(V + "/cameras", json={"code": "Q", "name": "Q", "warehouse_id": str(b.wh.id)}).status_code == 404
    assert c.post(V + "/attendance/clock", json={"employee_id": str(b.emp.id), "action": "in"}).status_code == 404
    ev = send(c, a.key("ingest"), vaqt=at(23)).json()["id"]
    assert c.post(f"{V}/events/{ev}/assign", json={"user_id": str(b.users["manager"].id)}).status_code == 422
    doc = b.client().post(V + "/documents", json={"doc_type": "outgoing", "number": "1", "doc_date": at(12).isoformat(), "warehouse_id": str(b.wh.id), "lines": [{"product_name": "Q", "quantity": 1}]}).json()["id"]
    assert c.post(f"{V}/events/{ev}/document", json={"document_id": doc}).status_code == 404


def test_lists_and_dashboard_are_isolated(a, b):
    send(b.client(), b.key("ingest"), vaqt=at(23), matn="BETA maxfiy hodisa")
    c = a.client()
    for p in ("/events?scope=all", "/employees", "/cameras", "/documents", "/audit-logs", "/dashboard", "/integrations", "/attendance", "/users", "/warehouses"):
        t = c.get(V + p).text
        assert "beta" not in t.lower() and str(b.org.id) not in t, p
    assert c.get(V + "/dashboard").json()["incidents"]["total"] == 0


def test_switch_org_only_to_membership(a, b, db):
    c = a.client()
    assert c.post(V + "/auth/switch-org", json={"org_id": str(b.org.id)}).status_code == 404
    db.add(m.Membership(org_id=b.org.id, user_id=a.users["owner"].id, role="viewer"))
    db.commit()
    r = c.post(V + "/auth/switch-org", json={"org_id": str(b.org.id)})
    assert r.json()["role"] == "viewer" and c.get(V + "/users").status_code == 403


# ---------- Kalitlar, fayllar, sirlar ----------
def test_api_key_scope_and_revocation(a, anon):
    owner = a.client()
    k = owner.post(V + "/integrations/keys", json={"name": "Kamera", "scope": "ingest"}).json()
    h = {"X-API-Key": k["key"]}
    assert send(anon, h).status_code == 201
    assert anon.post(V + "/bot/heartbeat", json={"telegram_ok": True}, headers=h).status_code == 401  # boshqa scope
    assert send(anon, {"X-API-Key": "noto‘g‘ri".encode()}).status_code == 401 and send(anon, {}).status_code == 401
    assert k["key"] not in owner.get(V + "/integrations").text
    owner.delete(f"{V}/integrations/keys/{k['id']}")
    assert send(anon, h).status_code == 401


def test_api_key_cannot_open_site(a, anon):
    assert anon.get(V + "/events", headers=a.key("ingest")).status_code == 401


@pytest.mark.parametrize("data", [b"<script>alert(1)</script>", b"MZ" + b"\0" * 200, b"\xff\xd8\xff\xe0 soxta jpeg", b"<svg xmlns='http://www.w3.org/2000/svg'/>"])
def test_non_image_is_never_saved(a, anon, data, db):
    """Yaroqsiz fayl diskka yozilmaydi. Hodisaning o'zi esa saqlanadi (test_bad_evidence_does_not_drop_event)."""
    assert send(anon, a.key("ingest"), img=data).status_code == 201
    assert db.scalar(select(m.EventEvidence.id)) is None and not (storage.root() / str(a.org.id)).exists()
    assert anon.post(V + "/ingest/heartbeat", data={"kamera": "CAM-01", "ishlayapti": "true"}, files={"kadr": ("k.jpg", data, "image/jpeg")}, headers=a.key("ingest")).status_code == 415


def test_upload_limits(a, anon):
    assert send(anon, a.key("ingest"), img=jpeg() + b"\0" * (5 * 1024 * 1024)).status_code == 201 and not (storage.root() / str(a.org.id)).exists()
    assert send(anon, a.key("ingest"), img=b"\0" * (60 * 1024 * 1024)).status_code == 413


def test_evidence_protected(a, anon):
    c = a.client()
    ev = send(anon, a.key("ingest"), img=jpeg(), vaqt=at(23)).json()["id"]
    item = c.get(f"{V}/events/{ev}").json()["evidence_items"][0]["id"]
    url = f"{V}/events/{ev}/evidence/{item}"
    r = c.get(url)
    assert r.status_code == 200 and r.content == jpeg() and "no-store" in r.headers["cache-control"] and r.headers["x-content-type-options"] == "nosniff"
    assert anon.get(url).status_code == 401 and a.client("viewer").get(url).status_code == 403
    assert a.client("viewer").get(f"{V}/events/{ev}").json()["evidence_items"] == []
    assert any(x["action"] == "evidence.view" for x in c.get(V + "/audit-logs").json()["items"])


def test_path_traversal(a):
    from app.errors import AppError
    from app.services import storage
    for p in ("../../etc/passwd", "/etc/passwd", f"{a.org.id}/../../../etc/passwd"):
        with pytest.raises(AppError):
            storage.resolve(p)


def test_sql_and_like_injection_is_literal(a):
    c = a.client()
    for q in ("' OR 1=1 --", "%", "_", "\\"):
        assert c.get(V + "/employees", params={"q": q}).json() == []


def test_audit_log_is_append_only(a, db):
    a.client()
    from sqlalchemy.exc import DBAPIError
    for sql in ("UPDATE audit_logs SET summary='x'", "DELETE FROM audit_logs"):
        with pytest.raises(DBAPIError):
            db.execute(text(sql))
        db.rollback()


def test_errors_do_not_leak(a, monkeypatch):
    from app.services import dashboard

    def boom(ctx):
        raise RuntimeError("postgresql://user:SIRLI@host")
    monkeypatch.setattr(dashboard, "build", boom)
    r = a.client().get(V + "/dashboard")
    assert r.status_code == 500 and "SIRLI" not in r.text and "Traceback" not in r.text


def test_security_headers(anon):
    h = anon.get("/api/health").headers
    assert h["x-frame-options"] == "DENY" and "frame-ancestors 'none'" in h["content-security-policy"]


def test_permission_matrix_is_consistent():
    from app import permissions
    used = set()
    import app.routers as pkg
    import pkgutil, importlib
    for mod in pkgutil.iter_modules(pkg.__path__):
        used |= set(re.findall(r'"([a-z]+\.[a-z]+)"', inspect.getsource(importlib.import_module(f"app.routers.{mod.name}")))) & permissions.ALL
    assert all(p <= permissions.ALL for p in ROLE_PERMISSIONS.values()) and "users.manage" in used


def test_demo_and_real_are_separate(db, a):
    d = World(db, "demo", is_demo=True)
    dc, rc = d.client(), a.client()
    assert dc.post(V + "/integrations/keys", json={"name": "kk", "scope": "ingest"}).status_code == 409
    assert dc.post(V + "/integrations/telegram/test").status_code == 409
    assert rc.post(V + "/demo/event", json={"scenario": "normal"}).status_code == 403
    assert rc.post(V + "/demo/face", json={"employee_id": str(a.emp.id), "scenario": "success"}).status_code == 403

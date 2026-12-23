import json
from datetime import timedelta

import httpx
import pytest
from conftest import at, jpeg, send
from sqlalchemy import select

from app import models as m
from app.errors import AppError
from app.services import faceid, onec
from app.services.faceid.base import Analysis
from app.timeutil import now

V = "/api/v1"
CHAT = 555001


def link(world, anon, role="manager", chat=CHAT):
    bot = getattr(world, "_bot", None) or world.key("bot")
    world._bot = bot
    code = world.client(role).post(V + "/integrations/telegram/link-code").json()["code"]
    r = anon.post(V + "/bot/link", json={"code": code, "chat_id": chat, "name": "T"}, headers=bot)
    assert r.status_code == 200, r.text
    return bot, code


def lease(anon, bot):
    return anon.post(V + "/bot/notifications/lease", json={}, headers=bot).json()["items"]


def result(anon, bot, nid, **kw):
    return anon.post(f"{V}/bot/notifications/{nid}/result", json=kw, headers=bot).json()["status"]


def test_link_code_single_use_and_scoped(a, b, anon):
    bot, code = link(a, anon)
    assert anon.post(V + "/bot/link", json={"code": code, "chat_id": 9}, headers=bot).status_code == 404
    code2 = a.client("manager").post(V + "/integrations/telegram/link-code").json()["code"]
    assert anon.post(V + "/bot/link", json={"code": code2, "chat_id": 9}, headers=b.key("bot")).status_code == 404


def test_delivery_success_and_no_duplicates(a, anon, db):
    bot, _ = link(a, anon)
    k = a.key("ingest")
    r = send(anon, k, key="e1", img=jpeg(), vaqt=at(23)).json()
    assert r["navbatga"] == 1 and send(anon, k, key="e1", img=jpeg(), vaqt=at(23)).json()["navbatga"] == 0
    items = lease(anon, bot)
    assert len(items) == 1 and lease(anon, bot) == []  # lease paytida ikkinchi marta berilmaydi
    n = items[0]
    assert n["chat_id"] == CHAT and n["url"] == f"https://hr.example.uz/hodisalar/{r['id']}" and n["has_image"] and "Ish vaqtidan tashqari" in n["text"]
    assert anon.get(f"{V}/bot/events/{r['id']}/image", headers=bot).content == jpeg()
    assert result(anon, bot, n["id"], ok=True, message_id=77) == "delivered" and lease(anon, bot) == []
    assert result(anon, bot, n["id"], ok=False, error="kech kelgan javob") == "delivered"
    ov = a.client().get(V + "/integrations").json()["telegram"]
    assert ov["queue"] == {"delivered": 1} and ov["last_success_at"]


def test_info_events_not_sent(a, anon):
    link(a, anon)
    assert send(anon, a.key("ingest"), vaqt=at(12)).json()["navbatga"] == 0


def test_retries_for_two_days_then_manual_retry(a, anon, db):
    """Telegram yarim kun ishlamasa ham xabar navbatda qoladi va tiklangach yetadi."""
    bot, _ = link(a, anon)
    send(anon, a.key("ingest"), vaqt=at(23))
    N = m.Notification.__table__
    c = a.client()
    alerts = lambda: c.get(V + "/dashboard").json()["alerts"]  # noqa: E731
    for i in range(12):
        db.execute(N.update().values(next_attempt_at=now() - timedelta(seconds=1), created_at=now() - timedelta(hours=4 * i)))
        db.commit()
        n = lease(anon, bot)[0]
        assert result(anon, bot, n["id"], ok=False, error="timeout") == "queued"
        assert lease(anon, bot) == []  # darhol qayta urinmaydi
        db.expire_all()
        assert db.scalar(select(m.Notification.next_attempt_at)) < now() + timedelta(seconds=301)
    assert alerts()["delayed_notifications"] == 1 and alerts()["failed_notifications"] == 0
    db.execute(N.update().values(next_attempt_at=now() - timedelta(seconds=1), created_at=now() - timedelta(hours=49)))
    db.commit()
    assert result(anon, bot, lease(anon, bot)[0]["id"], ok=False, error="timeout") == "failed" and alerts()["failed_notifications"] == 1
    row = c.get(V + "/integrations/telegram/notifications").json()[0]
    assert row["attempts"] == 13 and row["last_error"] == "timeout"
    assert c.post(f"{V}/integrations/telegram/notifications/{row['id']}/retry").status_code == 200 and len(lease(anon, bot)) == 1


def test_permanent_error_and_expired_lease(a, anon, db):
    bot, _ = link(a, anon)
    k = a.key("ingest")
    send(anon, k, key="1", vaqt=at(23))
    n = lease(anon, bot)[0]
    db.execute(m.Notification.__table__.update().values(lease_until=now() - timedelta(seconds=1)))  # bot yiqildi
    db.commit()
    again = lease(anon, bot)
    assert again[0]["id"] == n["id"] and result(anon, bot, n["id"], ok=False, error="bot was blocked", permanent=True) == "failed"


def test_recipient_loses_access_when_deactivated(a, anon):
    bot, _ = link(a, anon)
    send(anon, a.key("ingest"), vaqt=at(23))
    assert a.client().patch(f"{V}/users/{a.users['manager'].id}", json={"is_active": False}).status_code == 200
    assert lease(anon, bot) == []
    assert anon.get(V + "/bot/report", params={"chat_id": CHAT}, headers=bot).status_code == 403


def test_hr_role_cannot_receive_events(a, anon):
    assert a.client("hr").post(V + "/integrations/telegram/link-code").status_code == 403


def test_actions_from_telegram_are_audited(a, anon):
    bot, _ = link(a, anon)
    eid = send(anon, a.key("ingest"), vaqt=at(23)).json()["id"]
    act = lambda x, chat=CHAT, seen="new": anon.post(V + "/bot/action", json={"chat_id": chat, "event_id": eid, "action": x, "seen_status": seen}, headers=bot)  # noqa: E731
    assert act("investigate", 1).status_code == 403
    assert act("investigate").json()["status"] == "under_review" and act("recheck").status_code == 200
    assert act("normal").status_code == 409   # xabarda hamon "Yangi" turibdi
    assert act("normal", seen="under_review").json()["status"] == "resolved" and act("normal", seen="resolved").status_code == 409
    c = a.client()
    h = c.get(f"{V}/events/{eid}").json()["history"]
    assert [x["channel"] for x in h] == ["system", "telegram", "telegram", "telegram"] and h[1]["user"] == "Manager alfa"
    assert any(x["channel"] == "telegram" and x["action"] == "event.status" for x in c.get(V + "/audit-logs").json()["items"])


def test_old_button_cannot_override_decision_and_message_follows(a, anon, db):
    """Saytda tasdiqlangan hodisani eski Telegram tugmasi o'zgartira olmaydi, yetkazilgan xabar esa yangi holatga keladi."""
    bot, _ = link(a, anon)
    c, eid = a.client(), send(anon, a.key("ingest"), img=jpeg(), vaqt=at(23)).json()["id"]
    n = lease(anon, bot)[0]
    assert n["status"] == "new" and result(anon, bot, n["id"], ok=True, message_id=77) == "delivered" and lease(anon, bot) == []
    ok = c.post(f"{V}/events/{eid}/status", json={"status": "confirmed", "confirmed_kind": "inventory_discrepancy", "note": "12 quti kam", "version": 1})
    assert ok.status_code == 200 and len(ok.json()["notifications"]) == 1   # tahrir alohida xabar bo'lib ko'rinmaydi
    for action in ("normal", "investigate"):
        r = anon.post(V + "/bot/action", json={"chat_id": CHAT, "event_id": eid, "action": action}, headers=bot)
        assert r.status_code == 409 and r.json()["error"]["fields"]["status"] == "confirmed" and "Tasdiqlangan" in r.json()["error"]["fields"]["text"]
    e = c.get(f"{V}/events/{eid}").json()
    assert e["status"] == "confirmed" and e["confirmed_kind"] == "inventory_discrepancy"
    u = lease(anon, bot)
    assert len(u) == 1 and u[0]["kind"] == "update" and u[0]["message_id"] == 77 and "Holat: Tasdiqlangan" in u[0]["text"]
    # Tahrir yuborilayotgan paytda holat yana o'zgardi: yana bir marta tahrirlanadi
    assert c.post(f"{V}/events/{eid}/status", json={"status": "resolved", "version": e["version"]}).status_code == 200
    result(anon, bot, u[0]["id"], ok=True, message_id=77)
    u = lease(anon, bot)
    assert len(u) == 1 and "Holat: Yopilgan" in u[0]["text"] and result(anon, bot, u[0]["id"], ok=True, message_id=77) == "delivered" and lease(anon, bot) == []
    assert c.get(V + "/integrations").json()["telegram"]["queue"] == {"delivered": 1}


def test_late_message_shows_current_status(a, anon):
    """Telegram ishlamay turganda qaror chiqarilgan bo'lsa, kechikkan xabar eski holatni ko'rsatmaydi."""
    bot, _ = link(a, anon)
    eid = send(anon, a.key("ingest"), vaqt=at(23)).json()["id"]
    a.client().post(f"{V}/events/{eid}/status", json={"status": "under_review", "version": 1})
    n = lease(anon, bot)
    assert len(n) == 1 and n[0]["status"] == "under_review" and "Holat: Tekshiruvda" in n[0]["text"]


def test_dashboard_warns_about_bot_and_rejected_events(a, anon, db):
    c, bot = a.client(), a.key("bot")
    al = lambda: c.get(V + "/dashboard").json()["alerts"]  # noqa: E731
    beat = lambda **kw: anon.post(V + "/bot/heartbeat", json={"telegram_ok": True, **kw}, headers=bot)  # noqa: E731
    assert al()["bot"] is None                       # hali ulanmagan bot xato emas
    beat(rejected=2, rejected_reason="Sabab")
    assert al()["bot"] is None and al()["rejected_events"] == 2
    assert c.get(V + "/integrations").json()["telegram"]["rejected_reason"] == "Sabab"
    beat(telegram_ok=False)
    assert al()["bot"] == "telegram_error" and al()["rejected_events"] == 0
    db.execute(m.Integration.__table__.update().values(last_seen_at=now() - timedelta(minutes=10)))
    db.commit()
    assert al()["bot"] == "offline"


def test_viewer_can_receive_but_not_act(a, anon):
    bot, _ = link(a, anon, "viewer")
    eid = send(anon, a.key("ingest"), vaqt=at(23)).json()["id"]
    assert len(lease(anon, bot)) == 1
    assert anon.post(V + "/bot/action", json={"chat_id": CHAT, "event_id": eid, "action": "normal"}, headers=bot).status_code == 403


def test_legacy_chats_block_and_stop(a, anon):
    bot = a.key("bot")
    assert anon.post(V + "/bot/legacy-chats", json={"chat_ids": [11, 12]}, headers=bot).json()["added"] == 2
    assert anon.post(V + "/bot/legacy-chats", json={"chat_ids": [11, 12]}, headers=bot).json()["added"] == 0
    c, k = a.client(), a.key("ingest")
    assert send(anon, k, key="1", vaqt=at(23)).json()["navbatga"] == 2
    r = {x["name"][-5:-1]: x["id"] for x in c.get(V + "/integrations").json()["telegram"]["recipients"]}
    c.patch(f"{V}/integrations/telegram/recipients/{list(r.values())[0]}", json={"is_blocked": True})
    anon.post(V + "/bot/unsubscribe", json={"chat_id": 12}, headers=bot)
    assert send(anon, k, key="2", vaqt=at(23)).json()["navbatga"] == 0
    anon.post(V + "/bot/legacy-chats", json={"chat_ids": [11, 12], "resubscribe": True}, headers=bot)
    assert send(anon, k, key="3", vaqt=at(23)).json()["navbatga"] == 1  # admin bloki saqlanadi


def test_fallback_events_not_renotified(a, anon):
    link(a, anon)
    r = send(anon, a.key("ingest"), key="s1", yuborilgan="true", vaqt=at(23)).json()
    assert r["navbatga"] == 0
    assert a.client().get(f"{V}/events/{r['id']}").json()["history"][1]["action"] == "fallback_notified"


def test_bot_status_is_real(a, anon, db):
    c, bot = a.client(), a.key("bot")
    st = lambda: c.get(V + "/integrations").json()["telegram"]["state"]  # noqa: E731
    beat = lambda ok: anon.post(V + "/bot/heartbeat", json={"telegram_ok": ok, "username": "aqillik_bot", "error": None if ok else "Unauthorized"}, headers=bot)  # noqa: E731
    assert st() == "never"
    beat(True)
    assert st() == "connected"
    beat(False)
    assert st() == "telegram_error"
    db.execute(m.Integration.__table__.update().values(last_seen_at=now() - timedelta(minutes=10)))
    db.commit()
    assert st() == "disconnected"


def test_test_message_requires_recipient(a, anon):
    c = a.client()
    assert c.post(V + "/integrations/telegram/test").json()["error"]["code"] == "no_recipients"
    bot, _ = link(a, anon)
    assert c.post(V + "/integrations/telegram/test").json()["queued"] == 1 and lease(anon, bot)[0]["kind"] == "test"


def test_bot_reports(a, anon):
    bot, _ = link(a, anon)
    rep = lambda k: anon.get(V + "/bot/report", params={"chat_id": CHAT, "kind": k}, headers=bot).json()["text"]  # noqa: E731
    assert "qayd etilmagan" in rep("today") and "yo‘q" in rep("pending")
    send(anon, a.key("ingest"), vaqt=at(23))
    assert "Ochiq hodisalar: 1" in rep("pending") and "Ish vaqtidan" in rep("latest")


# ---------- Face ID (soxta provayder bilan qaror mantig'i; haqiqiy model test_faceid_real.py da) ----------
class FakeFace:
    name, has_liveness = "fake", True

    def __init__(self):
        self.next = Analysis(1, b"A", 0.99)

    def analyze(self, image):
        return self.next

    def distance(self, x, y):
        return 0.2 if x == y else 0.9


@pytest.fixture
def face():
    p = FakeFace()
    faceid.set_provider(p)
    yield p
    faceid.set_provider(None, "o‘rnatilmagan")


def shot(c, path):
    return c.post(V + path, files=[("frames", ("a.jpg", jpeg(), "image/jpeg"))])


def test_face_unavailable_is_honest(a):
    faceid.set_provider(None, "Face ID kutubxonalari o‘rnatilmagan")
    c = a.client()
    assert c.get(V + "/face/status").json()["ready"] is False and shot(c, "/face/check").status_code == 503


def test_face_enroll_requires_consent_and_check_flow(a, db, face):
    hr = a.client("hr")
    assert shot(hr, f"/face/enroll/{a.emp.id}").json()["error"]["code"] == "consent_required"
    assert hr.post(f"{V}/face/consent/{a.emp.id}", json={"document_ref": "Rozilik №1"}).status_code == 201
    face.next = Analysis(1, b"A", 0.3)
    assert shot(hr, f"/face/enroll/{a.emp.id}").json()["error"]["code"] == "spoof_suspected"
    face.next = Analysis(1, b"A", 0.95)
    assert shot(hr, f"/face/enroll/{a.emp.id}").status_code == 201
    assert db.scalar(select(m.FaceTemplate.embedding)) != b"A"  # shifrlangan

    for bad, code in ((Analysis(0), "no_face"), (Analysis(2), "multiple_faces"), (Analysis(1, b"A", 0.1), "spoof_suspected"), (Analysis(1, b"B", 0.99), "no_match")):
        face.next = bad
        assert shot(hr, "/face/check").json()["outcome"] == code
    assert db.scalar(select(m.AttendanceRecord.id)) is None
    face.next = Analysis(1, b"A", 0.97)
    r = shot(hr, "/face/check").json()
    assert r["outcome"] == "accepted_pending" and r["action"] == "in" and r["employee"] == "Alisher Karimov"
    rec = db.scalars(select(m.AttendanceRecord)).one()
    assert rec.verification == "pending" and rec.check_in_method == "face_id"   # tiriklik 0.97 bo'lsa ham
    # Menejer kirishni tasdiqlagan bo'lsa ham, Face ID bilan chiqish yozuvni qayta tasdiqqa qaytaradi
    db.execute(m.AttendanceRecord.__table__.update().values(verification="verified", check_in_at=now() - timedelta(hours=1)))
    db.commit()
    assert shot(hr, "/face/check").json()["action"] == "out"
    db.expire_all()
    assert db.scalars(select(m.AttendanceRecord.verification)).one() == "pending"
    assert len(hr.get(V + "/face/attempts").json()) == 6

    assert hr.delete(f"{V}/face/consent/{a.emp.id}").status_code == 204
    assert db.scalar(select(m.FaceTemplate.id)) is None


def test_face_without_liveness_needs_manager(a, db, face):
    hr = a.client("hr")
    hr.post(f"{V}/face/consent/{a.emp.id}", json={"document_ref": "Rozilik №1"})
    face.has_liveness, face.next = False, Analysis(1, b"A", None)
    shot(hr, f"/face/enroll/{a.emp.id}")
    r = shot(hr, "/face/check").json()
    assert r["outcome"] == "accepted_pending" and r["liveness"] is None
    assert db.scalars(select(m.AttendanceRecord.verification)).one() == "pending"


def test_termination_deletes_template_and_same_face_twice(a, db, face):
    c = a.client()
    e2 = c.post(V + "/employees", json={"code": "X-2", "full_name": "Ikkinchi"}).json()["id"]
    for e in (a.emp.id, e2):
        c.post(f"{V}/face/consent/{e}", json={"document_ref": "Rozilik"})
    assert shot(c, f"/face/enroll/{a.emp.id}").status_code == 201
    assert shot(c, f"/face/enroll/{e2}").json()["error"]["code"] == "duplicate_face"
    c.put(f"{V}/employees/{a.emp.id}", json={"code": "X-1", "full_name": "Alisher Karimov", "status": "terminated"})
    assert db.scalar(select(m.FaceTemplate.id)) is None


# ---------- 1C adapteri (soxta OData server) ----------
MAP = {"documents": [{"entity": "Document_Sale", "doc_type": "outgoing", "warehouse": "Wh_Key", "warehouse_catalog": "Catalog_Wh", "lines": "Goods",
                      "line_product": "P_Key", "line_quantity": "Qty", "product_catalog": "Catalog_P"}]}
G = "11111111-1111-1111-1111-111111111111"


def odata(req: httpx.Request) -> httpx.Response:
    if req.headers.get("authorization") != httpx.BasicAuth("u", "p")._auth_header:
        return httpx.Response(401)
    p = req.url.path.removeprefix("/base/odata/standard.odata/")
    if p == "":
        return httpx.Response(200, json={"value": [{"name": "Document_Sale"}]})
    if p == "Document_Sale":
        return httpx.Response(200, json={"value": [{"Ref_Key": G, "Number": "УТ-7 ", "Date": "2026-12-21T14:40:00", "Posted": True, "DeletionMark": False, "Wh_Key": G, "Goods": [{"P_Key": G, "Qty": 3}]}]})
    return httpx.Response(200, json={"Code": "Q-1 ", "Description": "Ombor A" if p.startswith("Catalog_Wh") else "Quti"})


def adapter(user="u", mapping=MAP):
    return onec.ODataAdapter("http://1c.local/base/odata/standard.odata", user, "p", mapping, httpx.MockTransport(odata))


def test_onec_adapter_against_mock(a, db):
    assert adapter().check_connection()["documents"] == ["Document_Sale"]
    org = db.get(m.Organization, a.org.id)
    assert onec.sync(db, org, adapter(), at(0, days_ago=30)) == {"created": 1, "updated": 0}
    assert onec.sync(db, org, adapter(), at(0, days_ago=30)) == {"created": 0, "updated": 1}
    db.commit()
    d = db.scalars(select(m.InventoryDocument)).one()
    assert (d.number, d.status, d.warehouse_id, d.lines[0].product_code) == ("УТ-7", "posted", a.wh.id, "Q-1")


def test_onec_errors_are_reported(a):
    with pytest.raises(AppError, match="login"):
        adapter("xato").check_connection()
    with pytest.raises(AppError, match="Document_X"):
        adapter(mapping=json.loads(json.dumps(MAP).replace("Document_Sale", "Document_X"))).check_connection()


def test_onec_never_shown_connected_without_config(a):
    c = a.client()
    o = c.get(V + "/integrations").json()["onec"]
    assert o["configured"] is False and o["ok"] is False and c.post(V + "/integrations/onec/check").status_code == 409

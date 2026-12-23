import io
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from conftest import at, jpeg, send
from openpyxl import Workbook, load_workbook
from PIL import Image
from sqlalchemy import func, select, update

from app import models as m
from app.services import watchdog
from app.timeutil import now, today

V = "/api/v1"


# ---------- Hodisa qabul qilish ----------
def test_legacy_contract_event_full_cycle(a, anon, db):
    """kamera.py yuboradigan ayni shakl: kamera nomi + matn + rasm."""
    r = send(anon, a.key("ingest"), kamera="Ombor A kamera", img=jpeg(), vaqt=at(22, 18))
    assert r.status_code == 201 and r.json()["muhimlik"] == "critical"
    c = a.client("manager")
    e = c.get(f"{V}/events/{r.json()['id']}").json()
    assert e["title"] == "Ish vaqtidan tashqari harakat" and e["person_count"] == 1 and e["camera_id"] == str(a.cam.id)
    assert e["ai_confidence"] is None and e["recon"]["status"] == "manual_review"  # o'ylab topilgan son yo'q
    assert c.post(f"{V}/events/{e['id']}/status", json={"status": "confirmed", "version": e["version"], "confirmed_kind": "other"}).status_code == 422  # izohsiz
    e = c.post(f"{V}/events/{e['id']}/status", json={"status": "under_review", "version": e["version"]}).json()
    assert e["assignee"] == "Manager alfa"
    stale = c.post(f"{V}/events/{e['id']}/status", json={"status": "resolved", "version": 1})
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "stale"
    e = c.post(f"{V}/events/{e['id']}/status", json={"status": "confirmed", "version": e["version"], "confirmed_kind": "inventory_discrepancy", "note": "Kamera va ombor tekshirildi"}).json()
    c.post(f"{V}/events/{e['id']}/notes", json={"note": "Qo‘shimcha izoh"})
    e = c.get(f"{V}/events/{e['id']}").json()
    assert [h["action"] for h in e["history"]] == ["received", "status", "status", "note"]
    owner = a.client()
    assert owner.get(V + "/dashboard").json()["incidents"]["confirmed_discrepancies"] == 1
    logs = [x["action"] for x in owner.get(V + "/audit-logs", params={"entity_id": e["id"]}).json()["items"]]
    assert logs == ["event.note", "event.status", "event.status"]
    assert c.post(f"{V}/events/{e['id']}/status", json={"status": "false_positive", "version": e["version"], "note": "x"}).status_code == 409


def test_working_hours_event_is_journal_only(a, anon):
    k = a.key("ingest")
    assert send(anon, k, vaqt=at(12)).json()["muhimlik"] == "info"
    assert send(anon, k, matn="Odam kadrdan chiqib ketdi", vaqt=at(23)).json()["muhimlik"] == "info"
    c = a.client()
    assert c.get(V + "/events").json()["total"] == 0 and c.get(V + "/events?scope=all").json()["total"] == 2


def test_idempotency(a, anon, db):
    k = a.key("ingest")
    r1, r2 = send(anon, k, key="abc", img=jpeg()), send(anon, k, key="abc", img=jpeg())
    assert r1.json()["id"] == r2.json()["id"] and r2.json()["dublikat"]
    # Kalitsiz eski klient: bir xil kadr ikki marta
    img = jpeg("red")
    assert not send(anon, k, img=img).json()["dublikat"] and send(anon, k, img=img).json()["dublikat"]
    assert db.scalar(select(func.count()).select_from(m.Event)) == 2 and db.scalar(select(func.count()).select_from(m.EventEvidence)) == 2


def test_idempotency_under_concurrency(a, anon, db):
    k = a.key("ingest")
    with ThreadPoolExecutor(8) as ex:
        rs = list(ex.map(lambda i: send(anon, k, key=f"k{i % 4}"), range(24)))
    assert {r.status_code for r in rs} == {201} and db.scalar(select(func.count()).select_from(m.Event)) == 4
    assert sorted(db.scalars(select(m.Event.number))) == [1, 2, 3, 4]


def test_same_key_in_two_orgs(a, b, anon):
    assert not send(anon, a.key("ingest"), key="x").json()["dublikat"] and not send(anon, b.key("ingest"), key="x").json()["dublikat"]


def test_bad_event_input(a, anon):
    k = a.key("ingest")
    assert send(anon, k, ishonch="0.9").status_code == 422 and send(anon, k, ishonch="95", model="yolo").status_code == 422
    assert send(anon, k, miqdor="-1").status_code == 422 and send(anon, k, matn="").status_code == 422


def test_unregistered_camera_is_kept_and_flagged(a, anon):
    r = send(anon, a.key("ingest"), kamera="Nomalum-9", vaqt=at(12)).json()
    e = a.client().get(f"{V}/events/{r['id']}").json()
    assert e["camera"] == "Nomalum-9" and e["rule_hits"][0]["rule"] == "unknown_camera"


def test_real_confidence_is_stored_with_model(a, anon):
    r = send(anon, a.key("ingest"), ishonch="0.8731", model="yolox_tiny", vaqt=at(23)).json()
    e = a.client().get(f"{V}/events/{r['id']}").json()
    assert e["ai_confidence"] == 0.8731 and e["ai_model"] == "yolox_tiny"


def test_video_evidence_and_range(a, anon):
    k = a.key("ingest")
    eid = send(anon, k, img=jpeg(), vaqt=at(23)).json()["id"]
    mp4 = b"\0\0\0\x18ftypmp42" + b"v" * 5000
    up = lambda d: anon.post(f"{V}/ingest/events/{eid}/video", files={"video": ("k.mp4", d, "video/mp4")}, headers=k)  # noqa: E731
    assert up(b"not video at all").status_code == 415 and up(mp4).status_code == 201
    assert up(mp4).json()["dublikat"] and up(mp4 + b"x").status_code == 409
    c = a.client()
    v = next(x for x in c.get(f"{V}/events/{eid}").json()["evidence_items"] if x["kind"] == "video")
    r = c.get(f"{V}/events/{eid}/evidence/{v['id']}", headers={"Range": "bytes=0-99"})
    assert r.status_code == 206 and len(r.content) == 100


def test_retention_keeps_what_is_under_review(a, anon, db):
    """Muddati o'tgan rasm va biometrika o'chadi; tasdiqlangan hodisa dalili va yozuvlarning o'zi qoladi."""
    from app.services import retention, storage
    k, c = a.key("ingest"), a.client()
    old, kept = (send(anon, k, img=jpeg(col), vaqt=at(23, i)).json()["id"] for i, col in enumerate(("red", "blue")))
    for eid, st in ((old, "false_positive"), (kept, "confirmed")):
        r = c.post(f"{V}/events/{eid}/status", json={"status": st, "version": 1, "note": "sinov xulosasi", "confirmed_kind": "other" if st == "confirmed" else None})
        assert r.status_code == 200, r.text
    assert retention.run() == (0, 0)
    db.execute(update(m.EventEvidence).values(created_at=now() - timedelta(days=91)))
    db.add(m.FaceTemplate(org_id=a.org.id, employee_id=a.emp.id, embedding=b"x", model="sinov", expires_at=now() - timedelta(days=1)))
    db.commit()
    paths = {str(e): db.scalar(select(m.EventEvidence.path).where(m.EventEvidence.event_id == e)) for e in (old, kept)}
    assert retention.run() == (1, 1) and retention.run() == (0, 0)
    assert not (storage.root() / paths[old]).exists() and (storage.root() / paths[kept]).exists()
    ev = c.get(f"{V}/events/{old}").json()
    assert ev["evidence_items"][0]["purged"] and ev["status"] == "false_positive"
    assert c.get(f"{V}/events/{old}/evidence/{ev['evidence_items'][0]['id']}").status_code == 404
    assert db.scalar(select(func.count()).select_from(m.FaceTemplate)) == 0


def test_only_expected_image_formats_are_decoded(a, anon):
    out = io.BytesIO()
    Image.new("RGB", (10, 10)).save(out, "TIFF")
    assert "JPEG" in send(anon, a.key("ingest"), img=out.getvalue()).json()["ogohlantirish"][0]


# ---------- Kamera holati ----------
def test_camera_state_only_from_heartbeat(a, anon, db):
    c, k = a.client(), a.key("ingest")
    st = lambda: c.get(V + "/cameras").json()[0]  # noqa: E731
    hb = lambda **f: anon.post(V + "/ingest/heartbeat", data={"kamera": "CAM-01", **f}, files={"kadr": ("k.jpg", jpeg(), "image/jpeg")}, headers=k)  # noqa: E731
    assert st()["state"] == "never" and st()["measured_fps"] is None
    assert hb(ishlayapti="true", fps="7.4").status_code == 200
    assert st()["state"] == "online" and st()["measured_fps"] == 7.4 and st()["snapshot_at"]
    assert c.get(f"{V}/cameras/{a.cam.id}/snapshot").status_code == 200
    hb(ishlayapti="false", xato="RTSP uzildi")
    assert st()["state"] == "error" and st()["last_error"] == "RTSP uzildi" and st()["measured_fps"] is None
    db.execute(m.Camera.__table__.update().values(last_heartbeat_at=now() - timedelta(minutes=5), capture_ok=True))
    db.commit()
    assert st()["state"] == "offline"
    d = c.get(V + "/dashboard").json()["cameras"]
    assert (d["total"], d["online"], d["failures"]) == (1, 0, 1)
    assert anon.post(V + "/ingest/heartbeat", data={"kamera": "yo'q", "ishlayapti": "true"}, headers=k).status_code == 404


# ---------- Hujjatlar ----------
def test_reconciliation_recheck_after_document(a, anon):
    c = a.client("manager")
    r = send(anon, a.key("ingest"), matn="3 quti chiqdi", turi="goods_movement", yonalish="outgoing", miqdor=3, mahsulot_kodi="Q-1", vaqt=at(14, 42)).json()
    e = c.get(f"{V}/events/{r['id']}").json()
    assert e["recon"]["status"] == "no_document" and e["title"] == "Hujjatsiz tovar harakati"
    doc = {"doc_type": "outgoing", "number": "420", "doc_date": at(14, 40).isoformat(), "warehouse_id": str(a.wh.id), "lines": [{"product_code": "q-1", "product_name": "Quti", "quantity": 3}]}
    did = c.post(V + "/documents", json=doc).json()["id"]
    assert c.post(V + "/documents", json=doc).status_code == 409
    e = c.post(f"{V}/events/{r['id']}/recheck").json()
    assert e["recon"]["status"] == "matched" and e["status"] == "new"  # avtomatik yopilmaydi
    e = c.post(f"{V}/events/{r['id']}/document", json={"document_id": did}).json()
    assert e["document"]["number"] == "420"
    assert c.get(f"{V}/documents/{did}").json()["events"][0]["id"] == r["id"]


CSV = """Отчет по складу;;;;;;;
;;;;;;;
Вид документа;Номер;Дата;Склад;Код;Номенклатура;Количество;Ответственный
Реализация товаров;ТД-1;21.12.2026 14:30:00;Ombor A;Q-1;Quti;3;Alisher Karimov
Реализация товаров;ТД-1;21.12.2026 14:30:00;Ombor A;Q-2;Karton;1 200,5;Alisher Karimov
Поступление товаров;ТД-2;21.12.2026;Ombor A;Q-1;Quti;40;Boshqa odam
Поступление товаров;ТД-3;21.12.2026;Yo'q ombor;Q-1;Quti;40;
Поступление товаров;ТД-4;21.12.2026;Ombor A;Q-1;Quti;abc;
"""


@pytest.mark.parametrize("enc", ["utf-8-sig", "cp1251"])
def test_csv_import(a, enc):
    c = a.client("accountant")
    up = lambda dry: c.post(V + "/documents/import", files={"file": ("1c.csv", CSV.encode(enc), "text/csv")}, data={"dry_run": dry}).json()  # noqa: E731
    r = up("true")
    assert (r["rows"], r["new"], r["error_count"], r["created"]) == (5, 2, 2, 0) and [e["row"] for e in r["errors"]] == [7, 8]
    assert c.get(V + "/documents").json()["total"] == 0
    assert up("false")["created"] == 2
    again = up("false")
    assert again["created"] == 0 and again["existing"] == 2
    docs = {d["number"]: d for d in c.get(V + "/documents").json()["items"]}
    assert docs["ТД-1"]["total_quantity"] == "1203.500" and docs["ТД-1"]["has_time"] and not docs["ТД-2"]["has_time"]


def xlsx(rows):
    wb, out = Workbook(), io.BytesIO()
    for r in rows:
        wb.active.append(r)
    wb.save(out)
    return out.getvalue()


def test_xlsx_import_and_bad_files(a):
    c = a.client()
    up = lambda d, n="f.xlsx": c.post(V + "/documents/import", files={"file": (n, d)}, data={"dry_run": "false"})  # noqa: E731
    r = up(xlsx([["Turi", "Raqam", "Sana", "Mahsulot", "Miqdor", "Holat"], ["Chiqim", 77, at(12).replace(tzinfo=None), "Quti", 5, "Qoralama"]]))
    assert r.json()["created"] == 1 and c.get(V + "/documents").json()["items"][0]["status"] == "draft"
    assert up(b"PK\x03\x04buzilgan").status_code == 422 and up(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"0" * 50).status_code == 415
    assert up(b"\x00\x01\x02binary", "a.csv").status_code == 415 and up(b"a;b\n1;2", "a.csv").json()["error"]["code"] == "missing_columns"


# ---------- Davomat va ish haqi ----------
def attend(c, emp, h_in, h_out, days_ago=1):
    return c.post(V + "/attendance", json={"employee_id": str(emp.id), "check_in_at": at(*h_in, days_ago=days_ago).isoformat(),
                                           "check_out_at": at(*h_out, days_ago=days_ago).isoformat() if h_out else None, "reason": "Terminal ishlamagan"})


def test_clock_in_out_and_corrections(a, db):
    c = a.client("manager")
    ck = lambda act: c.post(V + "/attendance/clock", json={"employee_id": str(a.emp.id), "action": act})  # noqa: E731
    assert ck("out").status_code == 409
    r = ck("in")
    assert r.status_code == 201 and ck("in").status_code == 409 and ck("out").json()["error"]["code"] == "double_scan"
    assert c.get(V + "/attendance/board").json()[0]["state"] in ("working", "late")
    assert c.get(V + "/dashboard").json()["attendance"]["working_now"] == 1
    rid = r.json()["id"]
    assert c.put(f"{V}/attendance/{rid}", json={"check_in_at": at(8).isoformat(), "check_out_at": at(17).isoformat()}).status_code == 422  # sababsiz
    x = c.put(f"{V}/attendance/{rid}", json={"check_in_at": at(8).isoformat(), "check_out_at": at(19).isoformat(), "reason": "Noto‘g‘ri vaqt"}).json()
    assert (x["regular_minutes"], x["overtime_minutes"]) == (480, 120)
    log = c.get(f"{V}/attendance/{rid}/corrections").json()
    assert log[0]["reason"] == "Noto‘g‘ri vaqt" and log[0]["before"]["check_out_at"] is None and log[0]["user"] == "Manager alfa"


def test_attendance_overlap_and_order(a):
    c = a.client()
    assert attend(c, a.emp, (8,), (12,)).status_code == 201
    assert attend(c, a.emp, (11,), (15,)).json()["error"]["code"] == "overlap" and attend(c, a.emp, (13,), (17,)).status_code == 201
    assert attend(c, a.emp, (17,), (8,), 2).status_code == 422 and attend(c, a.emp, (8,), (9,), -2).status_code == 422


def test_concurrent_clock_in_creates_one(a, db):
    c = a.client()
    with ThreadPoolExecutor(6) as ex:
        codes = list(ex.map(lambda _: c.post(V + "/attendance/clock", json={"employee_id": str(a.emp.id), "action": "in"}).status_code, range(6)))
    assert codes.count(201) == 1 and db.scalar(select(func.count()).select_from(m.AttendanceRecord)) == 1


def test_payroll_from_verified_attendance_only(a, db):
    c = a.client("owner")
    attend(c, a.emp, (8,), (19,), 1)                               # 8 soat + 2 qo'shimcha
    bad = attend(c, a.emp, (8,), (17,), 2).json()["id"]
    c.post(f"{V}/attendance/{bad}/verify", json={"verification": "rejected", "reason": "Kelmagan"})
    pend = attend(c, a.emp, (8,), (17,), 3).json()["id"]
    db.execute(m.AttendanceRecord.__table__.update().where(m.AttendanceRecord.id == pend).values(verification="pending"))
    db.commit()
    d = today()
    p = c.post(V + "/payroll/periods", json={"name": "Sinov davri", "start_date": str(d - timedelta(days=5)), "end_date": str(d - timedelta(days=1))}).json()
    r = p["records"][0]
    assert (r["days_worked"], r["base_amount"], r["overtime_amount"], r["total_amount"]) == ("1", "224000", "0", "224000")    # 2 soat qo'shimcha ish pulga ko'paytirilmaydi, faqat statistikada
    assert (r["full_days"], r["half_days"], r["overtime_minutes"]) == (1, 0, 120)
    assert p["warnings"][0]["code"] == "pending"
    assert c.post(V + "/payroll/periods", json={"name": "Ustma-ust", "start_date": str(d - timedelta(days=2)), "end_date": str(d)}).status_code == 409
    p = c.post(f"{V}/payroll/periods/{p['id']}/adjustments", json={"employee_id": str(a.emp.id), "kind": "bonus", "amount": 350000, "reason": "KPI bonus"}).json()
    p = c.post(f"{V}/payroll/periods/{p['id']}/adjustments", json={"employee_id": str(a.emp.id), "kind": "deduction", "amount": "58000", "reason": "Avans"}).json()
    assert p["records"][0]["total_amount"] == "516000.00" and Decimal(p["total"]) == 516000
    fin = lambda ack: c.post(f"{V}/payroll/periods/{p['id']}/finalize", json={"acknowledge_warnings": ack})  # noqa: E731
    # Tasdiqlanmagan yozuv davrni yakunlatmaydi, "tushundim" degan belgi bilan ham
    assert all(fin(x).json()["error"]["code"] == "blocking_warnings" for x in (False, True))
    assert c.post(f"{V}/attendance/{pend}/verify", json={"verification": "rejected", "reason": "Kelmagan"}).status_code == 200
    db.execute(m.AttendanceRecord.__table__.update().where(m.AttendanceRecord.id == pend).values(verification="verified", check_out_at=None))
    db.commit()
    assert fin(True).json()["error"]["code"] == "blocking_warnings"        # chiqishi yo'q yozuv ham
    db.execute(m.AttendanceRecord.__table__.update().where(m.AttendanceRecord.id == pend).values(verification="rejected"))
    db.commit()
    assert fin(True).json()["status"] == "finalized"
    # Yakunlangach: davr, davomat va stavka qulflanadi
    assert c.post(f"{V}/payroll/periods/{p['id']}/recalculate").status_code == 409 and c.delete(f"{V}/payroll/periods/{p['id']}").status_code == 409
    assert c.post(f"{V}/attendance/{pend}/verify", json={"verification": "verified"}).json()["error"]["code"] == "payroll_locked"
    assert attend(c, a.emp, (8,), (9,), 4).status_code == 409
    assert c.post(f"{V}/employees/{a.emp.id}/rates", json={"daily_rate": 1, "effective_from": str(d - timedelta(days=3))}).status_code == 409


def test_payroll_blocked_without_rate_or_negative(a, db):
    c = a.client()
    e2 = c.post(V + "/employees", json={"code": "X-2", "full_name": "Stavkasiz", "shift_id": str(a.shift.id)}).json()
    attend(c, type("E", (), {"id": e2["id"]}), (8,), (17,))
    d = str(at(8).date())
    p = c.post(V + "/payroll/periods", json={"name": "Davr", "start_date": d, "end_date": d}).json()
    assert p["warnings"][0]["code"] == "missing_rate"
    r = c.post(f"{V}/payroll/periods/{p['id']}/finalize", json={"acknowledge_warnings": True})
    assert r.status_code == 409 and r.json()["error"]["code"] == "blocking_warnings"


def test_payroll_exports(a):
    c = a.client("owner")
    c.put(f"{V}/employees/{a.emp.id}", json={"code": "X-1", "full_name": "=HYPERLINK(\"http://x\")", "shift_id": str(a.shift.id)})
    attend(c, a.emp, (8,), (19,))
    d = str(at(8).date())
    p = c.post(V + "/payroll/periods", json={"name": "Dekabr", "start_date": d, "end_date": d}).json()
    r = c.get(f"{V}/payroll/periods/{p['id']}/export.xlsx")
    ws = load_workbook(io.BytesIO(r.content)).active
    cells = {x.value: x for row in ws.iter_rows() for x in row if x.value is not None}
    assert cells['=HYPERLINK("http://x")'].data_type == "s"  # formula emas, matn
    assert 224000 in cells and "Kunlik stavka, so‘m" in cells and "Soat" not in cells and "attachment" in r.headers["content-disposition"]
    pdf = c.get(f"{V}/payroll/periods/{p['id']}/export.pdf")
    assert pdf.content[:5] == b"%PDF-" and len(pdf.content) > 5000
    assert c.get(V + "/attendance/export.xlsx").content[:2] == b"PK"
    assert a.client("manager").get(f"{V}/payroll/periods/{p['id']}/export.pdf").status_code == 403


# ---------- Persistentlik ----------
def test_data_survives_engine_restart(a, anon):
    from app.db import engine
    eid = send(anon, a.key("ingest"), img=jpeg(), vaqt=at(23)).json()["id"]
    engine.dispose()
    assert a.client().get(f"{V}/events/{eid}").status_code == 200


def test_dashboard_empty_org(b):
    d = b.client().get(V + "/dashboard").json()
    assert d["incidents"]["total"] == 0 and d["payroll"] is None and d["cameras"]["online"] == 0 and d["movements"] == []


def test_demo_seed_is_labelled(db):
    from app.services import demo
    from app.security import hash_password
    from conftest import _HASH
    org = m.Organization(name="Demo", slug="demo", is_demo=True)
    u = m.User(email="owner@demo.uz", full_name="Demo", password_hash=_HASH)
    db.add_all([org, u])
    db.flush()
    db.add(m.Membership(org_id=org.id, user_id=u.id, role="owner"))
    demo.seed(db, org, u)
    db.commit()
    assert hash_password and set(db.scalars(select(m.Event.source))) == {"demo"} and all(db.scalars(select(m.EventEvidence.is_demo)))
    # Demo ham ishonch o'ylab topmaydi: simulyatsiya va skaner hodisasida ishonch yo'q (haqiqiylarini test_surveillance.py tekshiradi)
    assert all(x is None for x in db.scalars(select(m.Event.ai_confidence).where(m.Event.is_simulated | (m.Event.category == "goods_movement"))))
    assert set(db.scalars(select(m.InventoryDocument.source))) == {"demo"}
    from fastapi.testclient import TestClient
    from app.main import app
    from conftest import PASSWORD
    c = TestClient(app)
    c.headers["X-CSRF-Token"] = c.post(V + "/auth/login", json={"email": "owner@demo.uz", "password": PASSWORD}).json()["csrf_token"]
    for sc, sev in (("no_document", "warning"), ("after_hours", "critical"), ("normal", "info")):
        assert c.post(V + "/demo/event", json={"scenario": sc}).json()["severity"] == sev
    assert c.get(V + "/dashboard").json()["is_demo"] is True


# ---------- Hodisa hech qachon yo'qolmaydi ----------

def test_wrong_camera_clock_never_loses_event(a, anon):
    """Soati noto'g'ri kompyuter: vaqt tuzatiladi yoki server vaqti olinadi, hodisa va xabar baribir yaratiladi."""
    c, k = a.client(), a.key("ingest")
    get = lambda r: c.get(f"{V}/events/{r.json()['id']}").json()  # noqa: E731
    off = lambda e: abs((datetime.fromisoformat(e["occurred_at"]) - now()).total_seconds())  # noqa: E731
    for wrong in (now() + timedelta(hours=3), now() - timedelta(days=400)):
        r = send(anon, k, vaqt=wrong, qurilma_vaqti=wrong + timedelta(seconds=1))   # qurilma soati aytilgan: aniq tuzatiladi
        e = get(r)
        assert r.status_code == 201 and off(e) < 60 and e["rule_hits"][-1]["rule"] == "clock_fixed"
        assert ("oldinda" if wrong > now() else "orqada") in r.json()["ogohlantirish"][0]
    for wrong in (now() + timedelta(hours=1), now() - timedelta(days=31), "kecha", "9999-12-31T23:59:59+00:00"):
        r = send(anon, k, vaqt=wrong)
        e = get(r)
        assert r.status_code == 201 and off(e) < 60 and e["severity"] != "info" and e["rule_hits"][-1]["rule"] == "clock_unknown"
    late = send(anon, k, vaqt=now() - timedelta(hours=5), qurilma_vaqti=now()).json()   # navbatda turib kechikkan, soati to'g'ri
    assert late["ogohlantirish"] == [] and 17900 < off(get(type("R", (), {"json": lambda s: late})())) < 18100


def test_clock_fix_decides_after_hours(a, anon):
    """3 soat orqada qolgan soat tungi harakatni kunduzgi qilib ko'rsatmasin."""
    real = at(20, 30)
    r = send(anon, a.key("ingest"), vaqt=real - timedelta(hours=3), qurilma_vaqti=now() - timedelta(hours=3)).json()
    assert r["muhimlik"] == "critical"


def test_bad_evidence_does_not_drop_event(a, anon, db):
    k, c = a.key("ingest"), a.client()
    for img, reason in ((b"\xff\xd8" + b"0" * (6 * 1024 * 1024), "5 MB"), (b"<html>", "JPEG")):
        r = send(anon, k, img=img, vaqt=at(23))
        e = c.get(f"{V}/events/{r.json()['id']}").json()
        assert r.status_code == 201 and reason in r.json()["ogohlantirish"][0]
        assert e["evidence_items"] == [] and [h for h in e["history"] if h["action"] == "evidence_rejected" and reason in h["note"]]


# ---------- Kamera nazorati ----------

def beat(anon, k, ok=True):
    return anon.post(V + "/ingest/heartbeat", data={"kamera": "CAM-01", "ishlayapti": str(ok).lower(), "xato": "" if ok else "Kabel uzildi"}, headers=k)


def test_silent_camera_opens_one_event_and_reports_recovery(a, anon, db):
    k, c = a.key("ingest"), a.client()
    beat(anon, k)
    assert watchdog.run() == 0
    beat(anon, k, ok=False)
    lost = now() - timedelta(minutes=12)
    move = lambda t: (db.execute(m.Camera.__table__.update().values(last_frame_at=t)), db.commit())  # noqa: E731
    move(lost)
    assert watchdog.run() == 1 and watchdog.run() == 0   # bitta uzilish — bitta hodisa
    it = c.get(V + "/events").json()["items"]
    assert len(it) == 1 and it[0]["title"] == "Kamera ishlamayapti" and it[0]["severity"] in ("warning", "critical") and "Kabel uzildi" in it[0]["description"]
    beat(anon, k)
    h = c.get(f"{V}/events/{it[0]['id']}").json()
    assert h["history"][-1]["action"] == "camera_recovered" and "12 daqiqa" in h["description"] and h["status"] == "new"
    move(now() - timedelta(minutes=5))                   # yarim soat ichida yana uzildi: xabar yog'ilmaydi
    assert watchdog.run() == 0
    db.execute(m.Event.__table__.update().values(received_at=now() - timedelta(hours=1)))
    db.commit()
    assert watchdog.run() == 1
    db.execute(m.Camera.__table__.update().values(is_active=False, last_frame_at=now() - timedelta(minutes=50)))
    db.execute(m.Event.__table__.update().values(received_at=now() - timedelta(hours=1)))
    db.commit()
    assert watchdog.run() == 0


# ---------- Face ID yozuvlarini birga tasdiqlash ----------

def test_verify_many_only_pending_closed_own(a, b, db):
    mk = lambda w, d, out=True, ver="pending": m.AttendanceRecord(org_id=w.org.id, employee_id=w.emp.id, shift_id=w.shift.id, work_date=at(8, 0, d).date(), check_in_at=at(8, 0, d),  # noqa: E731
                                                                  check_out_at=at(17, 0, d) if out else None, check_in_method="face_id", verification=ver, regular_minutes=480)
    good, open_, rej, alien = mk(a, 3), mk(a, 4, out=False), mk(a, 5, ver="rejected"), mk(b, 3)
    db.add_all([good, open_, rej, alien])
    db.commit()
    ids = [str(x.id) for x in (good, open_, rej, alien)]
    c = a.client("manager")
    assert c.post(V + "/attendance/verify-many", json={"ids": ids}).json() == {"verified": 1, "skipped": 3}
    db.expire_all()
    assert [x.verification for x in (good, open_, rej, alien)] == ["verified", "pending", "rejected", "pending"]
    assert c.get(f"{V}/attendance/{good.id}/corrections").json()[0]["user"] == "Manager alfa"
    assert a.client("viewer").post(V + "/attendance/verify-many", json={"ids": ids}).status_code == 403

"""API shartnomasi: v1.0 mijozlari buzilmasin, xato shakli bir xil bo'lsin, TypeScript tiplari haqiqiy javobga mos kelsin, baza uzilishi to'g'ri qaytsin."""
import json
import re
from pathlib import Path

import pytest
from conftest import send
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import db as appdb, main
from app.main import app

V = "/api/v1"
TYPES = Path(__file__).resolve().parents[2] / "frontend" / "src" / "lib" / "types.ts"


def contract() -> dict:
    d = app.openapi()
    schemas = d["components"]["schemas"]

    def props(s):
        s = schemas[s["$ref"].rsplit("/", 1)[-1]] if "$ref" in s else s
        return set(s.get("required", [])), set(s.get("properties", {}))
    out = {}
    for path, methods in d["paths"].items():
        for method, o in methods.items():
            ps = [x for x in o.get("parameters", []) if x["in"] == "query"]
            r = {"query": {x["name"] for x in ps}, "query_required": {x["name"] for x in ps if x.get("required")}, "body": set(), "body_required": set()}
            for c in (o.get("requestBody", {}).get("content") or {}).values():
                r["body_required"], r["body"] = props(c["schema"])
            out[f"{method.upper()} {path}"] = r
    return out


def test_v1_contract_is_preserved():
    """contract_v1.json — topshirilgan v1.0 arxividan olingan muzlatilgan nusxa. Yangi maydon qo'shish mumkin, eskisini olib tashlash yoki majburiy qilish mumkin emas."""
    old, new = json.loads((Path(__file__).parent / "contract_v1.json").read_text("utf-8")), contract()
    assert len(old) == 92
    for op, o in old.items():
        assert op in new, f"{op} yo'qolgan"
        n = new[op]
        for kind in ("query", "body"):
            assert set(o.get(kind, [])) <= n[kind], f"{op}: {kind} maydoni yo'qolgan"
            assert n[f"{kind}_required"] <= set(o.get(f"{kind}_required", [])), f"{op}: yangi majburiy maydon"


def test_published_schema_is_current():
    """docs/openapi.json koddan orqada qolmasin: cd backend && python tools/hujjat.py"""
    f = Path(__file__).resolve().parents[2] / "docs" / "openapi.json"
    assert json.loads(f.read_text("utf-8")) == json.loads(json.dumps(app.openapi()))


def test_every_error_has_one_shape(a, anon):
    c = a.client()
    body = {"code": "C", "name": "C", "work_start": "08:00", "work_end": "18:00", "work_days": [1, 2]}
    c.post(V + "/warehouses", json=body)
    cases = {401: anon.get(V + "/events"), 403: a.client("viewer").post(V + "/warehouses", json=body), 404: c.get(V + "/events/00000000-0000-0000-0000-000000000000"), 405: c.patch(V + "/events"), 409: c.post(V + "/warehouses", json=body),
             422: c.post(V + "/warehouses", json={}), 413: c.post(V + "/warehouses", content=b"x", headers={"Content-Length": str(10**9)})}
    for code, r in cases.items():
        e = r.json()["error"]
        assert r.status_code == code and set(e) == {"code", "message", "fields"} and e["message"], (code, r.text)
    assert "name" in cases[422].json()["error"]["fields"] and c.get(V + "/events", params={"sort": "id; DROP TABLE"}).status_code == 422
    assert c.get("/api/v1/yoq").json()["error"]["code"] == "http_error"


def test_database_failure_is_503_and_recovers(a, anon, monkeypatch):
    c, k = a.client(), a.key("ingest")
    broken = sessionmaker(create_engine("postgresql+psycopg://x:maxfiy_parol@127.0.0.1:1/x", connect_args={"connect_timeout": 1}))
    with monkeypatch.context() as mp:
        mp.setattr(appdb, "SessionLocal", broken)
        mp.setattr(main, "SessionLocal", broken)
        for r in (c.get(V + "/dashboard"), c.post(V + "/warehouses", json={}), send(anon, k), anon.get("/api/health")):
            assert r.status_code == 503 and r.json()["error"]["code"] == "db_unavailable" and r.headers["Retry-After"] and "maxfiy" not in r.text
    assert c.get(V + "/dashboard").status_code == 200 and send(anon, k).status_code in (200, 201)     # baza qaytgach, qayta ishga tushirish kerak emas


# ---------- frontend tiplari haqiqiy javobga mosmi ----------
def interfaces() -> dict[str, tuple[set[str], set[str]]]:
    """types.ts dagi har interfeysning yuqori darajadagi maydonlari: (majburiy, ixtiyoriy)."""
    src, out = re.sub(r"//.*", "", TYPES.read_text("utf-8")), {}
    for m in re.finditer(r"export interface (\w+)(?:<\w+>)?(?: extends (\w+)(?:<\w+>)?)? \{", src):
        i, depth, flat = m.end(), 1, ""
        while depth:
            ch = src[i]
            depth += (ch == "{") - (ch == "}")
            flat += ch if depth == 1 and ch not in "{}" else ";" if depth == 0 else ""
            i += 1
        need, opt = set(), set()
        for name, q in re.findall(r"(?:^|[;\n])\s*(\w+)(\??):", flat):
            (opt if q else need).add(name)
        base = out.get(m[2] or "", (set(), set()))
        out[m[1]] = (need | base[0], opt | base[1])
    return out


@pytest.mark.skipif(not TYPES.is_file(), reason="frontend manbasi yo'q")
def test_typescript_types_match_real_responses(d):
    t = interfaces()
    get = lambda p, **q: d.get(V + p, params=q).json()  # noqa: E731
    ev, mism = get("/events")["items"][0], d.post(V + "/demo/event", json={"scenario": "mismatch"}).json()
    fin = get("/finance/entries")["items"][0]
    period = get("/payroll/periods")[0]
    rep = get("/reports", kind="weekly")["items"][0]
    full, cfg = get(f"/reports/{rep['id']}"), get("/reports/settings")
    checks = [("Me", get("/auth/me")), ("Dashboard", get("/dashboard")), ("Monitoring", get("/monitoring")), ("Camera", get("/cameras")[0]), ("EventBrief", ev), ("EventFull", get(f"/events/{ev['id']}")), ("EventCard", mism),
              ("AlertPage", get("/alerts")), ("SiteAlert", get("/alerts")["items"][0]), ("Employee", get("/employees")[0]), ("Warehouse", get("/warehouses")[0]), ("Shift", get("/shifts")[0]), ("Org", get("/organization")), ("Period", period),
              ("Integrations", get("/integrations")), ("FinUnit", get("/finance/units")[0]), ("FinOverview", get("/finance/overview")), ("FinEntries", get("/finance/entries")), ("FinEntry", fin), ("FinEntryFull", get(f"/finance/entries/{fin['id']}")),
              ("Profitability", get("/finance/profitability")), ("Impact", get(f"/finance/incidents/{mism['id']}")), ("Exposure", get("/finance/overview")["exposures"]["items"][0]), ("RepSummary", get("/reports/summary")), ("RepCard", rep), ("RepFull", full), ("RepBody", full["report"]), ("RepFinance", full["report"]["finance"]), ("RepMetric", full["report"]["metrics"][0]),
              ("RepObservation", full["report"]["observations"][0]), ("RepEvidence", full["report"]["observations"][0]["evidence"]), ("RepIncident", full["report"]["incidents"][0]), ("RepDelivery", full["deliveries"][0]), ("RepSettings", cfg), ("RepSchedule", cfg["schedules"][0]), ("RepPerson", cfg["people"][0]), ("RepRules", cfg["rules"])]
    for name, body in checks:
        assert name in t, f"{name} interfeysi types.ts da yo'q"
        need, opt = t[name]
        assert isinstance(body, dict) and need <= set(body), f"{name}: javobda yo'q maydonlar {sorted(need - set(body))}"
    assert len(checks) == 37

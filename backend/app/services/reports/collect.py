"""Aniq yig'indilar. Hamma son shu yerda, bazadagi yozuvlardan hisoblanadi; AI bu yerga kirmaydi."""
import uuid
from collections import Counter
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ... import models as m
from ...audit import plain
from ...timeutil import TASHKENT, day_bounds, fmt, local, now
from .. import dashboard, finance, live
from ..payroll import tidy
from .schema import KIND_GROUPS, MONTHS, group_digits

CLOSED = ("confirmed", "false_positive", "resolved")
SAFETY = ("ppe_violation", "fall_detected")
MAX_ROWS = 2000
ZERO = Decimal(0)


class SourceMismatch(Exception):
    """Ikki mustaqil hisob bir-biriga teng chiqmadi: hisobot chiqarilmaydi."""


# ---------- davrlar ----------
def previous(kind: str, start: datetime, end: datetime) -> tuple[datetime, datetime]:
    """Taqqoslash davri. Kunlik: kechagi kunning xuddi shu soatigacha. Oylik: oldingi to'liq oy. Qolgani: xuddi shuncha uzunlikdagi oldingi davr."""
    if kind == "monthly" or (local(start).day == 1 and local(end).day == 1 and local(end).time() == time(0)):
        s = finance.shift_months(local(start).date(), -((local(end).year - local(start).year) * 12 + local(end).month - local(start).month) or -1)
        return day_bounds(s)[0], start
    if kind in ("daily", "critical"):
        return start - timedelta(days=1), end - timedelta(days=1)
    d = (local(end - timedelta(seconds=1)).date() - local(start).date()).days + 1
    return start - timedelta(days=d), end - timedelta(days=d)


def label(kind: str, start: datetime, end: datetime) -> str:
    a, b = local(start), local(end - timedelta(seconds=1))
    if kind == "critical":
        return fmt(end, "%d.%m.%Y %H:%M")
    if a.date() == b.date():
        return f"{a:%d.%m.%Y}" + ("" if local(end).time() == time(0) else f", {local(end):%H:%M} gacha")
    if a.day == 1 and local(end).day == 1 and local(end).time() == time(0) and (a.year, a.month) == (b.year, b.month):
        return f"{MONTHS[a.month - 1]} {a.year}"
    return f"{a:%d.%m.%Y} – {b:%d.%m.%Y}"


def dates(start: datetime, end: datetime) -> tuple[date, date]:
    return local(start).date(), local(end - timedelta(seconds=1)).date()


# ---------- xom qatorlar ----------
def _events(db: Session, org_id: uuid.UUID, d0: datetime, d1: datetime, unit_of: dict) -> list[dict]:
    E = m.Event
    cols = (E.id, E.number, E.occurred_at, E.category, E.severity, E.is_incident, E.recon_status, E.person_count, E.camera_id, E.camera_label, E.warehouse_id, E.zone, E.title, E.is_simulated, E.object_count, E.product_code, E.status)
    names = ("id", "number", "at", "category", "severity", "incident", "recon", "people", "camera_id", "camera", "warehouse_id", "zone", "title", "simulated", "quantity", "product", "status")
    rows = [dict(zip(names, r)) for r in db.execute(select(*cols).where(E.org_id == org_id, E.occurred_at >= d0, E.occurred_at < d1).order_by(E.occurred_at))]
    for r in rows:
        r["units"] = [unit_of[r["warehouse_id"]]] if r["warehouse_id"] in unit_of else []
    return rows


def _status_at(db: Session, org_id: uuid.UUID, t: datetime) -> dict[uuid.UUID, str]:
    """Har hodisaning t lahzadagi holati, qarorlar tarixidan. O'tgan davr hisobotini keyin tuzsa ham son o'sha paytdagidek chiqadi."""
    H = m.EventHistory
    return dict(db.execute(select(H.event_id, H.to_status).where(H.org_id == org_id, H.created_at <= t, H.to_status.is_not(None)).order_by(H.event_id, H.id.desc()).distinct(H.event_id)).tuples().all())


def _open(db: Session, org_id: uuid.UUID, t: datetime, unit_of: dict) -> list[dict]:
    E, st = m.Event, _status_at(db, org_id, t)
    return [{"id": i, "number": n, "at": at, "units": [unit_of[w]] if w in unit_of else []} for i, n, at, w in db.execute(select(E.id, E.number, E.occurred_at, E.warehouse_id).where(E.org_id == org_id, E.is_incident, E.occurred_at < t).order_by(E.occurred_at))
            if st.get(i, "new") not in CLOSED]


def _attendance(db: Session, org_id: uuid.UUID, d0: date, d1: date, unit_of: dict, shops: set) -> list[dict]:
    A = m.AttendanceRecord
    out = []
    for a in db.scalars(select(A).where(A.org_id == org_id, A.work_date.between(d0, d1), A.verification != "rejected").order_by(A.work_date, A.check_in_at)):
        u = {unit_of[a.warehouse_id]} if a.warehouse_id in unit_of else set()
        if a.employee.finance_unit_id in shops:
            u.add(a.employee.finance_unit_id)
        out.append({"employee_id": a.employee_id, "date": a.work_date, "late": a.late_minutes, "overtime": a.overtime_minutes, "regular": a.regular_minutes, "out": a.check_out_at, "in": a.check_in_at, "state": a.verification, "units": list(u)})
    return out


def _expected(db: Session, org_id: uuid.UUID, d0: date, d1: date, as_of: datetime, unit_of: dict, shops: set) -> list[dict]:
    """Smenasi bo'yicha kelishi kerak bo'lganlar: kishi-kun. Hali boshlanmagan smena kutilmaydi."""
    out = []
    for e in db.scalars(select(m.Employee).where(m.Employee.org_id == org_id, m.Employee.status == "active", m.Employee.shift_id.is_not(None))):
        u = ({unit_of[e.warehouse_id]} if e.warehouse_id in unit_of else set()) | ({e.finance_unit_id} if e.finance_unit_id in shops else set())
        d = max(d0, e.hired_on or d0)
        while d <= d1:
            if d.isoweekday() in e.shift.work_days and datetime.combine(d, e.shift.start_time, tzinfo=TASHKENT) + timedelta(minutes=e.shift.grace_minutes) <= as_of:
                out.append({"employee_id": e.id, "date": d, "units": list(u)})
            d += timedelta(days=1)
    return out


# ---------- ko'rsatkichlar ----------
def _pick(rows: list[dict], units: set | None) -> list[dict]:
    return rows if units is None else [r for r in rows if units.intersection(r["units"])]


def ops_metrics(ev: list[dict], reviewed: list[dict], open_: list[dict], as_of: datetime) -> dict:
    inc = [e for e in ev if e["incident"]]
    return {"incidents": len(inc), "critical": sum(e["severity"] == "critical" for e in inc), "zone": sum(e["category"] == "zone_breach" for e in ev), "people": sum((e["people"] or 1) for e in ev if e["category"] == "person_appeared"),
            "vehicles": sum(e["category"] == "vehicle_detected" for e in ev), "safety": sum(e["category"] in SAFETY for e in ev), "camera_failures": sum(e["category"] == "camera_error" for e in ev),
            "reviewed": len(reviewed), "open": len(open_), "open_old": sum(e["at"] < as_of - timedelta(days=1) for e in open_)}


def doc_metrics(ev: list[dict], docs: list[dict]) -> dict:
    g = [e for e in ev if e["category"] == "goods_movement"]
    return {"goods": len(g), "discrepancies": sum(e["recon"] in ("mismatch", "no_document") for e in g), "manual_review": sum(e["recon"] == "manual_review" for e in g),
            "docs_in": sum(d["type"] == "incoming" for d in docs), "docs_out": sum(d["type"] == "outgoing" for d in docs)}


def work_metrics(att: list[dict], exp: list[dict], as_of: datetime) -> dict:
    came = {(a["employee_id"], a["date"]) for a in att}
    return {"present": len(came), "late": len({(a["employee_id"], a["date"]) for a in att if a["late"]}), "absent": len({(x["employee_id"], x["date"]) for x in exp} - came), "overtime": str((Decimal(sum(a["overtime"] for a in att)) / 60).quantize(Decimal("0.1"))),
            "no_checkout": sum((a["out"] is None or a["out"] > as_of) and a["in"] < as_of - timedelta(hours=16) for a in att), "pending_att": sum(a["state"] == "pending" for a in att)}


def _buckets(kind: str, start: datetime, end: datetime) -> tuple[list[str], object]:
    d0, d1 = dates(start, end)
    if d0 == d1:
        return [f"{h:02d}" for h in range(24)], lambda at: local(at).hour
    n = (d1 - d0).days + 1
    return [f"{d0 + timedelta(days=i):%d.%m}" for i in range(n)], lambda at: ((at if isinstance(at, date) and not isinstance(at, datetime) else local(at).date()) - d0).days


def series(kind: str, start: datetime, end: datetime, ev: list[dict], att: list[dict]) -> dict:
    x, idx = _buckets(kind, start, end)
    out = {"x": x, "hourly": len(x) == 24 and dates(start, end)[0] == dates(start, end)[1], **{k: [0] * len(x) for k in ("incidents", "zone", "people", "vehicles", "present", "late")}}
    for e in ev:
        i = idx(e["at"])
        out["incidents"][i] += e["incident"]
        for k, c in (("zone", "zone_breach"), ("vehicles", "vehicle_detected"), ("people", "person_appeared")):
            out[k][i] += ((e["people"] or 1) if k == "people" else 1) if e["category"] == c else 0
    for a in att:
        i = idx(a["in"]) if out["hourly"] else idx(a["date"])
        if 0 <= i < len(x):
            out["present"][i] += 1
            out["late"][i] += bool(a["late"])
    return out


def _first(db: Session, col, org_col, org_id) -> date | None:
    v = db.scalar(select(func.min(col)).where(org_col == org_id))
    return local(v).date() if isinstance(v, datetime) else v


def cameras(db: Session, org_id: uuid.UUID, unit_of: dict) -> list[dict]:
    out = []
    for c in db.scalars(select(m.Camera).where(m.Camera.org_id == org_id, m.Camera.is_active).order_by(m.Camera.code)):
        st = "demo" if c.source == "demo" else dashboard.camera_state(c)
        out.append({"id": c.id, "name": c.name, "state": st, "working": st in ("demo", "online"), "offline": st in ("offline", "error"), "last": c.last_heartbeat_at, "live": c.source == "real" and live.streaming(c.id), "units": [unit_of[c.warehouse_id]] if c.warehouse_id in unit_of else []})
    return out


def collect(db: Session, org: m.Organization, kind: str, start: datetime, end: datetime, scopes: list[tuple[uuid.UUID, ...]], event: m.Event | None = None) -> dict:
    groups = [g for g in KIND_GROUPS[kind] if g != "finance" or org.is_demo]
    p0, p1 = previous(kind, start, end)
    (d0, d1), (q0, q1) = dates(start, end), dates(p0, p1)
    U = m.FinanceUnit
    units = list(db.scalars(select(U).where(U.org_id == org.id, U.is_active).order_by(U.kind.desc(), U.name)))
    unit_of, shops = {u.warehouse_id: u.id for u in units if u.warehouse_id}, {u.id for u in units if u.kind == "workshop"}
    name = {u.id: u.name for u in units}
    ev, ev0 = _events(db, org.id, start, end, unit_of), _events(db, org.id, p0, p1, unit_of)
    H, E = m.EventHistory, m.Event
    rev = lambda a, b: [{"units": [unit_of[w]] if w in unit_of else []} for _, w in db.execute(select(H.event_id, E.warehouse_id).join(E, E.id == H.event_id).where(H.org_id == org.id, H.action == "status", H.user_id.is_not(None), H.created_at >= a, H.created_at < b).distinct())]  # noqa: E731
    r1, r0, op1, op0 = rev(start, end), rev(p0, p1), _open(db, org.id, end, unit_of), _open(db, org.id, p1, unit_of)
    att, att0 = _attendance(db, org.id, d0, d1, unit_of, shops), _attendance(db, org.id, q0, q1, unit_of, shops)
    ex1, ex0 = _expected(db, org.id, d0, d1, end, unit_of, shops), _expected(db, org.id, q0, q1, p1, unit_of, shops)
    D = m.InventoryDocument
    docs = lambda a, b: [{"type": t, "units": [unit_of[w]] if w in unit_of else []} for t, w in db.execute(select(D.doc_type, D.warehouse_id).where(D.org_id == org.id, D.status == "posted", D.doc_date >= a, D.doc_date < b))]  # noqa: E731
    dc1, dc0 = docs(start, end), docs(p0, p1)
    cams = cameras(db, org.id, unit_of)
    slack = timedelta(days=0 if kind in ("daily", "critical") else 2)      # dam olish kunidan boshlangan davr ham to'liq hisoblanadi
    has = lambda first: first is not None and first <= q0 + slack  # noqa: E731
    ok_ops, ok_work, ok_docs = has(_first(db, E.occurred_at, E.org_id, org.id)), has(_first(db, m.AttendanceRecord.work_date, m.AttendanceRecord.org_id, org.id)), has(_first(db, D.doc_date, D.org_id, org.id))

    def scope(us: set | None) -> dict:
        e1, e0, a1, a0 = _pick(ev, us), _pick(ev0, us), _pick(att, us), _pick(att0, us)
        cur, old = {}, {}
        cs = _pick(cams, us)
        if "ops" in groups:
            cur |= ops_metrics(e1, _pick(r1, us), _pick(op1, us), end) | {"cameras_active": sum(c["working"] for c in cs), "cameras_offline": sum(c["offline"] for c in cs)}
            old |= ops_metrics(e0, _pick(r0, us), _pick(op0, us), p1)
            if not org.is_demo:   # bu modellar yo'q: haqiqiy tashkilotda "0 ta" deb ko'rsatish yolg'on xotirjamlik bo'lardi
                cur.pop("safety")
                old.pop("safety")
            top = Counter(x["camera"] for x in e1 if x["incident"]).most_common(1)
            if top:
                cur |= {"top_camera": top[0][0], "top_camera_count": top[0][1]}
        if "docs" in groups:
            cur |= doc_metrics(e1, _pick(dc1, us))
            old |= doc_metrics(e0, _pick(dc0, us))
        if "workforce" in groups:
            cur |= work_metrics(a1, _pick(ex1, us), end)
            old |= work_metrics(a0, _pick(ex0, us), p1)
        comp = {**dict.fromkeys(ops_metrics([], [], [], end), ok_ops), **dict.fromkeys(doc_metrics([], []), ok_docs and ok_ops), **dict.fromkeys(work_metrics([], [], end), ok_work)}
        return {"metrics": {k: {"value": v, "previous": old.get(k), "comparable": k in old and comp.get(k, False)} for k, v in cur.items()}, "series": series(kind, start, end, e1, a1)}

    out: dict = {"v": 1, "org": org.name, "is_demo": org.is_demo, "kind": kind, "groups": groups, "period": {"start": start, "end": end, "label": label(kind, start, end)}, "previous": {"start": p0, "end": p1, "label": label("" if kind == "critical" else kind, p0, p1)},
                 "scopes": {"all": scope(None), **{"+".join(str(x) for x in sorted(s, key=str)): scope(set(s)) for s in {(u.id,) for u in units} | set(scopes)}}, "units": [{"id": u.id, "name": u.name, "kind": u.kind} for u in units]}
    keep = ("id", "number", "at", "category", "severity", "status", "recon", "camera", "zone", "title", "simulated", "incident", "quantity", "units")
    st = _status_at(db, org.id, end)
    out["events"] = [{**{k: e[k] for k in keep}, "status": st.get(e["id"], "new")} for e in sorted(ev, key=lambda e: (not e["incident"], e["severity"] != "critical", e["at"]))[:MAX_ROWS]] if {"ops", "docs"} & set(groups) else []
    out["cameras"] = [{k: c[k] for k in ("id", "name", "state", "last", "units")} for c in cams] if "ops" in groups else []
    out["open_refs"] = [{k: e[k] for k in ("id", "number", "units")} for e in op1[-200:]] if "ops" in groups else []
    if "workforce" in groups:
        out["attendance"] = _people(db, att, ex1, end)
    if "docs" in groups:
        out["discrepancies"] = _discrepancies(db, ev)
    if "finance" in groups:
        _finance(db, org, out, kind, end, d0, d1, q0, q1, name)
    if "payroll" in groups:
        _payroll(db, org, out, kind, d0, d1, q0, q1)
    if out.get("finance", {}).get("draft_payroll"):   # joriy davrda ish haqi hali xarajatga tushmagan: taqqoslash soxta o'sish ko'rsatadi
        for k in ("expenses", "net", "payroll_expense"):
            out["scopes"]["all"]["metrics"][k]["comparable"] = False
    if event is not None:
        x = out["event"] = {**_event(db, org, event), "units": [unit_of[event.warehouse_id]] if event.warehouse_id in unit_of else []}
        for sc in out["scopes"].values():
            sc["metrics"]["same_hour"] = {"value": x["same_hour"], "previous": None, "comparable": False}
            sc["metrics"]["same_week"] = {"value": x["same_week"], "previous": x["same_before"], "comparable": ok_ops}
            sc["metrics"]["on_duty_now"] = {"value": x["on_duty"] or 0, "previous": None, "comparable": False}
    out["gaps"] = _gaps(org, kind, out, cams, ok_ops, ok_work, len(ev))
    out["source"] = {"collected_at": now(), "events": len(ev), "attendance": len(att), "documents": len(dc1), "entries": out.get("finance", {}).get("entries_total", 0)}
    out["checks"] = verify(db, org, out, start, end)
    return plain(out)


def _people(db: Session, att: list[dict], exp: list[dict], as_of: datetime) -> list[dict]:
    ids = {a["employee_id"] for a in att} | {x["employee_id"] for x in exp}
    emps = {e.id: e for e in db.scalars(select(m.Employee).where(m.Employee.id.in_(ids)))}
    came, units = {(a["employee_id"], a["date"]) for a in att}, {}
    for r in [*att, *exp]:
        units.setdefault(r["employee_id"], set()).update(r["units"])
    out = []
    for i in ids:
        mine = [a for a in att if a["employee_id"] == i]
        out.append({"code": emps[i].code, "name": emps[i].full_name, "position": emps[i].position, "days": len({a["date"] for a in mine}), "late": len({a["date"] for a in mine if a["late"]}), "late_minutes": sum(a["late"] for a in mine),
                    "regular_minutes": sum(a["regular"] for a in mine), "overtime_minutes": sum(a["overtime"] for a in mine), "absent": len({x["date"] for x in exp if x["employee_id"] == i and (i, x["date"]) not in came}), "units": list(units[i])})
    return sorted(out, key=lambda x: x["name"])


def _discrepancies(db: Session, ev: list[dict]) -> list[dict]:
    bad = [e for e in ev if e["category"] == "goods_movement" and e["recon"] in ("mismatch", "no_document")][:200]
    rows = {e.id: e for e in db.scalars(select(m.Event).where(m.Event.id.in_([b["id"] for b in bad])))}
    out = []
    for b in bad:
        c = next(iter((rows[b["id"]].recon_details or {}).get("candidates", [])), None)
        q = b["quantity"]
        out.append({"id": b["id"], "number": b["number"], "at": b["at"], "product": b["product"], "observed": q, "document": c["number"] if c and b["recon"] == "mismatch" else None, "documented": c["quantity"] if c and b["recon"] == "mismatch" else None,
                    "diff": abs(q - Decimal(c["quantity"])) if c and q is not None and b["recon"] == "mismatch" else q, "recon": b["recon"], "units": b["units"]})
    return out


def _finance(db: Session, org: m.Organization, out: dict, kind: str, end: datetime, d0: date, d1: date, q0: date, q1: date, name: dict) -> None:
    F = m.FinanceEntry
    t, p, ok = finance.totals(db, org.id, d0, d1), finance.totals(db, org.id, q0, q1), finance.has_history(db, org.id, q0)
    by, by0, zero = finance.by_unit(db, org.id, d0, d1), finance.by_unit(db, org.id, q0, q1), finance.pack((0, 0, 0, 0))
    xs = [x for x in finance.open_exposures(db, org.id) if x.event.occurred_at < end]     # keyingi hodisalar o'tgan davr hisobotiga tushmaydi
    wait = db.scalar(select(func.count()).select_from(F).where(F.org_id == org.id, F.status == "pending", F.entry_date <= d1))
    M = out["scopes"]["all"]["metrics"]
    put = lambda k, v, old=None: M.__setitem__(k, {"value": v, "previous": old, "comparable": ok and old is not None})  # noqa: E731
    for k, src in (("revenue", "revenue"), ("expenses", "expenses"), ("net", "net"), ("operating", "operating"), ("payroll_expense", "payroll"), ("losses", "losses")):
        put(k, t[src], p[src])
    put("unallocated", by.get(None, zero)["expenses"], by0.get(None, zero)["expenses"])
    if kind == "daily":
        m0 = d1.replace(day=1)
        mt, mp = finance.totals(db, org.id, m0, d1), finance.totals(db, org.id, *finance.previous(m0, d1))
        for k in ("revenue", "expenses", "net"):
            put(f"mtd_{k}", mt[k], mp[k])
    put("exposure", sum((x.amount for x in xs), ZERO))
    put("pending_fin", wait)
    rows = [{"id": u, "name": name.get(u, "Nofaol bo‘linma"), "kind": next((x["kind"] for x in out["units"] if x["id"] == u), "workshop"), **by.get(u, zero), "previous_net": by0.get(u, zero)["net"]} for u in list(name) + [k for k in by if k and k not in name]]
    busy = [r for r in rows if r["revenue"] or r["expenses"]]
    if len(busy) > 1:
        hi, lo = max(busy, key=lambda r: r["net"]), min(busy, key=lambda r: r["net"])
        for k, v in (("best_unit", hi["name"]), ("best_unit_net", hi["net"]), ("worst_unit", lo["name"]), ("worst_unit_net", lo["net"])):
            put(k, v)
    cats = finance.categories(db, org.id, d0, d1)
    if cats["expense"]:
        put("top_expense", cats["expense"][0]["label"].lower())
        put("top_expense_amount", cats["expense"][0]["amount"])
    m1 = d1.replace(day=1)
    mon = finance.monthly(db, org.id, finance.shift_months(m1, -5), d1)
    cond = (F.org_id == org.id, F.status == "approved", F.entry_date.between(d0, d1))
    entries = db.scalars(select(F).where(*cond).order_by(F.entry_date, F.number).limit(MAX_ROWS))
    out["finance"] = {"comparable": ok, "entries_total": db.scalar(select(func.count()).select_from(F).where(*cond)), "units": rows, "unallocated": {**by.get(None, zero), "previous_net": by0.get(None, zero)["net"]}, "categories": cats, "months": [{"month": x, **mon.get(x, zero)} for x in finance.month_list(finance.shift_months(m1, -5), d1)],
                      "entries": [{"code": f"F-{e.number:05d}", "date": e.entry_date, "kind": e.kind, "category": finance.CATEGORY[e.category], "description": e.description, "units": ", ".join(x.unit.name if x.unit else "Taqsimlanmagan" for x in e.lines), "amount": e.amount} for e in entries],
                      "exposures": [{"event": x.event.number, "event_id": x.event_id, "title": x.event.title, "amount": x.amount} for x in xs[:20]], "draft_payroll": finance.draft_payroll(db, org.id, d0, d1)}


def _payroll(db: Session, org: m.Organization, out: dict, kind: str, d0: date, d1: date, q0: date, q1: date) -> None:
    """Shu davr ichida tugagan ish haqi davrlari. Qoralama ham ko'rsatiladi, lekin holati bilan."""
    P = m.PayrollPeriod
    get = lambda a, b: list(db.scalars(select(P).where(P.org_id == org.id, P.end_date.between(a, b)).order_by(P.end_date)))  # noqa: E731
    ps, old = get(d0, d1), get(q0, q1)
    out["payroll"] = {"periods": [{"id": p.id, "name": p.name, "status": p.status, "total": sum((r.total_amount for r in p.records), ZERO)} for p in ps],
                      "employees": [{"period": p.name, "code": r.employee_code, "name": r.employee_name, "position": r.position, "days": str(tidy(r.days_worked)), "norm": r.norm_days, "method": p.method, "rate": " / ".join(dict.fromkeys(group_digits(Decimal(x["rate"])) for x in r.rates)) or "—", "regular_minutes": r.regular_minutes, "overtime_minutes": r.overtime_minutes, "base": r.base_amount, "overtime": r.overtime_amount,
                                     "bonus": r.bonus_amount, "deduction": r.deduction_amount, "total": r.total_amount} for p in ps for r in p.records]}
    if not ps:
        return
    s = lambda xs, f: sum((getattr(r, f) for p in xs for r in p.records), ZERO)  # noqa: E731
    M = out["scopes"]["all"]["metrics"]
    for k, f in (("payroll_total", "total_amount"), ("payroll_overtime", "overtime_amount"), ("payroll_bonus", "bonus_amount"), ("payroll_deduction", "deduction_amount")):
        M[k] = {"value": s(ps, f), "previous": s(old, f) if old else None, "comparable": bool(old)}
    M["payroll_people"] = {"value": len({r.employee_id for p in ps for r in p.records}), "previous": len({r.employee_id for p in old for r in p.records}) if old else None, "comparable": bool(old)}
    M["payroll_state"] = {"value": "yakunlangan" if all(p.status == "finalized" for p in ps) else "qoralama, hali yakunlanmagan", "previous": None, "comparable": False}


def _event(db: Session, org: m.Organization, e: m.Event) -> dict:
    from .. import attendance
    E = m.Event
    same = lambda a, b: db.scalar(select(func.count()).select_from(E).where(E.org_id == org.id, E.category == e.category, E.camera_id == e.camera_id, E.occurred_at >= a, E.occurred_at < b))  # noqa: E731
    t = e.occurred_at
    x = db.scalars(select(m.LossExposure).where(m.LossExposure.event_id == e.id)).first() if org.is_demo else None
    return {"id": e.id, "number": e.number, "title": e.title, "description": e.description, "category": e.category, "severity": e.severity, "at": t, "camera": e.camera_label, "zone": e.zone, "place": e.warehouse.name if e.warehouse else None, "simulated": e.is_simulated,
            "rules": [h["text"] for h in e.rule_hits], "recon": e.recon_status, "recon_summary": (e.recon_details or {}).get("summary"), "on_duty": len(attendance.on_duty(db, org.id, e.warehouse_id, t)) if e.warehouse_id else None,
            "same_hour": db.scalar(select(func.count()).select_from(E).where(E.org_id == org.id, E.is_incident, E.category.in_(("zone_breach", *SAFETY)), E.camera_id == e.camera_id, E.occurred_at > t - timedelta(hours=1), E.occurred_at <= t)), "same_week": same(t - timedelta(days=7), t), "same_before": same(t - timedelta(days=14), t - timedelta(days=7)), "exposure": x.amount if x else None}


def _gaps(org: m.Organization, kind: str, out: dict, cams: list[dict], ok_ops: bool, ok_work: bool, n: int) -> list[dict]:
    """To'liq bo'lmagan ma'lumot ochiq aytiladi."""
    g, M = [], out["scopes"]["all"]["metrics"]
    add = lambda group, text: g.append({"group": group, "text": text}) if group in out["groups"] or group == "none" else None  # noqa: E731
    if not cams:
        add("ops", "Kamera ulanmagan, kuzatuv ko‘rsatkichlari bo‘sh.")
    elif n == 0:
        add("ops", "Bu davrda kameralardan birorta qayd kelmagan.")
    if cams and not org.is_demo:
        add("ops", "Himoya vositasi va yiqilishni aniqlash modeli yo‘q, bular tekshirilmagan.")
    off = [c["name"] for c in cams if c["offline"]]
    if off:
        add("ops", f"Aloqasiz kamera: {', '.join(off[:5])}. Ulardan kelmagan hodisalar bu hisobda yo‘q.")
    if cams and kind != "critical":
        add("ops", "Kameralar holati hisobot tuzilgan paytdagi holat.")
    if n and not ok_ops and kind != "critical":
        add("ops", "Oldingi davr uchun kamera yozuvlari to‘liq emas, shuning uchun tendensiya ko‘rsatilmadi.")
    if not ok_work and kind != "critical":
        add("workforce", "Oldingi davr davomati to‘liq emas, taqqoslanmadi.")
    if M.get("pending_att", {}).get("value"):
        add("workforce", "Tasdiqlanmagan davomat yozuvlari ham sanalgan, ish haqiga kirmaydi.")
    if n > MAX_ROWS:
        add("ops", f"Excel ro‘yxatida eng muhim {MAX_ROWS} ta qayd bor, yig‘indilar esa hammasidan hisoblangan.")
    if not org.is_demo and "finance" in KIND_GROUPS[kind]:
        g.append({"group": "finance", "text": "Daromad va xarajat ma’lumoti ulanmagan. Moliyaviy modul hozircha faqat demo tashkilotda ishlaydi."})
    if "finance" in out and any(out["scopes"]["all"]["metrics"][k]["value"] for k in ("exposure", "pending_fin")):
        add("finance", "Ehtimoliy xavf va tasdiq kutayotgan yozuvlar hisobot tuzilgan paytdagi holat. Ular xarajatga kirmaydi.")
    if out.get("finance", {}).get("entries_total", 0) > MAX_ROWS:
        add("finance", f"Excel ro‘yxatida birinchi {MAX_ROWS} ta moliyaviy yozuv bor, yig‘indilar esa hammasidan hisoblangan.")
    if "finance" in out and not out["finance"]["comparable"]:
        add("finance", "Oldingi davr uchun moliyaviy yozuvlar to‘liq emas, taqqoslanmadi.")
    for p in out.get("finance", {}).get("draft_payroll", []):
        add("finance", f"{p['name']} ish haqi yakunlanmagan va xarajatga kirmagan. Shu sababli xarajat va natija oldingi davr bilan taqqoslanmadi.")
    if "payroll" in out and not out["payroll"]["periods"] and kind in ("monthly", "financial"):
        add("payroll", "Bu davrda tugagan ish haqi davri yo‘q.")
    return g


# ---------- ikkinchi, mustaqil hisob ----------
def verify(db: Session, org: m.Organization, out: dict, start: datetime, end: datetime) -> list[dict]:
    """Python yig'indilari SQL bilan boshqa yo'ldan qayta sanaladi. Bittasi ham teng chiqmasa, hisobot chiqarilmaydi."""
    M, E = {k: v["value"] for k, v in out["scopes"]["all"]["metrics"].items()}, m.Event
    base = (E.org_id == org.id, E.occurred_at >= start, E.occurred_at < end)
    n = lambda *c: db.scalar(select(func.count()).select_from(E).where(*base, *c))  # noqa: E731
    checks: list[tuple[str, object, object]] = []
    if "ops" in out["groups"]:
        checks += [("Hodisalar soni", M["incidents"], n(E.is_incident)), ("Kritik hodisalar", M["critical"], n(E.is_incident, E.severity == "critical")), ("Zona buzilishi", M["zone"], n(E.category == "zone_breach")), ("Transport", M["vehicles"], n(E.category == "vehicle_detected")),
                   ("Aniqlangan odam", M["people"], db.scalar(select(func.coalesce(func.sum(func.coalesce(func.nullif(E.person_count, 0), 1)), 0)).where(*base, E.category == "person_appeared"))), ("Vaqt bo‘yicha yig‘indi", M["incidents"], sum(out["scopes"]["all"]["series"]["incidents"]))]
    if "docs" in out["groups"]:
        checks.append(("Hujjatdan farqlar", M["discrepancies"], n(E.category == "goods_movement", E.recon_status.in_(["mismatch", "no_document"]))))
    if "workforce" in out["groups"]:
        A, (d0, d1) = m.AttendanceRecord, dates(start, end)
        checks.append(("Davomat", M["present"], db.scalar(select(func.count()).select_from(select(A.employee_id, A.work_date).where(A.org_id == org.id, A.work_date.between(d0, d1), A.verification != "rejected").distinct().subquery()))))
    if "finance" in out:
        F, (d0, d1) = m.FinanceEntry, dates(start, end)
        s = lambda k: db.scalar(select(func.coalesce(func.sum(F.amount), 0)).where(F.org_id == org.id, F.status == "approved", F.kind == k, F.entry_date.between(d0, d1)))  # noqa: E731
        f = out["finance"]
        checks += [("Daromad", M["revenue"], s("income")), ("Xarajat", M["expenses"], s("expense")), ("Natija = daromad − xarajat", M["net"], M["revenue"] - M["expenses"]), ("Xarajat tarkibi", M["expenses"], M["operating"] + M["payroll_expense"] + M["losses"]),
                   ("Bo‘linmalar + taqsimlanmagan", M["net"], sum((u["net"] for u in f["units"]), ZERO) + f["unallocated"]["net"])]
    if "payroll_total" in M:
        checks.append(("Ish haqi", M["payroll_total"], sum((Decimal(p["total"]) for p in out["payroll"]["periods"]), ZERO)))
    bad = [c for c in checks if Decimal(str(c[1])) != Decimal(str(c[2]))]
    if bad:
        raise SourceMismatch("; ".join(f"{a}: {b} ≠ {c}" for a, b, c in bad))
    return [{"name": a, "ok": True} for a, *_ in checks]

"""Rolga ko'ra ko'rinish. Sayt, Telegram, PDF va Excel faqat shu funksiya natijasidan chiqadi, xom nusxani hech biri ko'rmaydi."""
import hashlib
import json
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from ... import models as m
from ...errors import AppError
from ...i18n import _ as T, current, figures, tree, use
from ...permissions import ROLE_LABELS, effective
from ...timeutil import fmt
from .schema import GROUPS, KIND_GROUPS, KINDS, METRICS, MUST, RULES, change, show

NEED = {"ops": "events.view", "docs": "documents.view", "workforce": "attendance.view", "finance": "finance.view", "payroll": "payroll.view"}
# Rol hisobotda nimani oladi. Rolning umumiy ruxsati bilan kesishadi: ikkalasi ham kerak
ROLE_GROUPS = {"owner": tuple(GROUPS), "director": tuple(GROUPS), "manager": ("ops", "docs", "workforce"), "hr": ("workforce",), "accountant": ("finance", "payroll"), "viewer": ("ops", "docs", "workforce")}

CORE = {"incidents", "critical", "open", "cameras_active", "cameras_offline", "present", "late", "absent", "revenue", "expenses", "net", "payroll_total"}    # nol bo'lsa ham ko'rsatiladi


@dataclass(frozen=True)
class Audience:
    role: str
    groups: tuple[str, ...]
    units: tuple[str, ...] = ()     # bo'sh = butun tashkilot

    @property
    def scope(self) -> str:
        return "+".join(sorted(self.units)) or "all"


FULL = Audience("director", tuple(GROUPS))


def audience(role: str, units: list | None, access: bool | None) -> Audience | None:
    """None = hisobot olmaydi. Kuzatuvchi faqat alohida ruxsat berilsa; ega va direktor doim butun tashkilotni ko'radi."""
    perms = effective(role, access)
    if "reports.view" not in perms:
        return None
    us = () if role in ("owner", "director", "accountant") else tuple(sorted(str(u) for u in units or []))
    gs = tuple(g for g in ROLE_GROUPS[role] if NEED[g] in perms)
    return Audience(role, gs, us) if gs else None


def for_member(x: m.Membership) -> Audience | None:
    return audience(x.role, x.report_units, x.report_access) if x.is_active and x.user.is_active else None


def for_user(db: Session, org_id, user_id) -> Audience | None:
    x = db.scalars(select(m.Membership).where(m.Membership.org_id == org_id, m.Membership.user_id == user_id)).first()
    return for_member(x) if x else None


def visible_kinds(a: Audience) -> list[str]:
    return [k for k, gs in KIND_GROUPS.items() if set(gs) & set(a.groups) and MUST.get(k, a.groups[0]) in a.groups]


def digest(data: dict, narrative: dict) -> str:
    return hashlib.sha256(json.dumps([data, narrative], ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def engine_text(r: m.Report, sections: list[dict]) -> dict:
    ai = [s for s in sections if s["engine"] == "ai"]
    if not ai:
        why = next((s["note"] for s in sections if s.get("note")), None)
        return {"kind": "rules", "text": f"{'DEMO: x' if r.is_demo else 'X'}ulosa qoidalar asosida tuzilgan, AI modeli {'javob bermadi' if why else 'ulanmagan'}." + (f" Sabab: {why}." if why else "")}
    model = ai[0]["model"]
    part = "" if len(ai) == len(sections) else ", qolgan bo‘limlar qoidalar asosida"
    return {"kind": "ai" if len(ai) == len(sections) else "mixed", "model": model, "text": f"{'DEMO: i' if r.is_demo else 'I'}zohni AI modeli yozgan ({model}{part}). Raqamlarni server hisoblagan."}


PARTS = ("summary", "observations", "recommendations")


def _spoken(s: dict, to: str, r: m.Report, scope: str) -> dict:
    """Bo'lim matni tanlangan tilda. Qoida matnini lug'at o'giradi, AI matni har tilda alohida yozilib, alohida tekshirilgan (narrate.build)."""
    x = (s.get("langs") or {}).get(to)
    if x is None and to != "uz" and s["engine"] == "ai":       # bu tilni o'sha paytda hech kim tanlamagan edi: nusxadagi raqamlardan qoida matni
        from . import narrate  # doira importdan qochish
        M, us = r.data["scopes"][scope]["metrics"], None if scope == "all" else set(scope.split("+"))
        return narrate.finish({**narrate.rules(s["group"], r.kind, M, r.data), "note": "AI bu tilda yozmagan"}, s["group"], M, r.data, us)
    return s if not x else {**s, **{p: [{**i, "text": figures(i["text"], to)} for i in x[p]] for p in PARTS}, "engine": x["engine"], "note": x.get("note")}


def view(r: m.Report, a: Audience, lang: str | None = None) -> dict:
    """Shu odam ko'rishi mumkin bo'lgan qism, shu odam tilida (lang berilmasa — so'rov tili)."""
    to = lang or current()
    with use(to):
        out = _view(r, a, to)
    return out if to == "uz" else tree(out, to)


def _view(r: m.Report, a: Audience, to: str) -> dict:
    d = r.data
    groups = [g for g in d["groups"] if g in a.groups]
    if not groups or r.kind not in visible_kinds(a) or r.kind == "critical" and a.units and not set(a.units) & set(d["event"]["units"]):
        raise AppError(404, "not_found", "Hisobot topilmadi.")
    sc = d["scopes"].get(a.scope)
    if sc is None:   # bo'linma keyin biriktirilgan: butun tashkilot raqamlarini o'rniga ko'rsatib bo'lmaydi
        raise AppError(409, "scope_missing", "Bu hisobot tuzilganda siz biriktirilgan bo‘linmalar hali belgilanmagan edi. Yangisini tuzishni so‘rang.")
    us = set(a.units)
    mine = lambda rows: rows if not us else [x for x in rows if us.intersection(x["units"])]  # noqa: E731
    M = {k: v for k, v in sc["metrics"].items() if METRICS[k].group in groups}
    secs = [_spoken(s, to, r, a.scope) for s in r.narrative.get(a.scope, []) if s["group"] in groups]
    metrics = [{"key": k, "label": METRICS[k].label, "group": METRICS[k].group, "unit": METRICS[k].unit, "kpi": METRICS[k].kpi and (k in CORE or bool(v["value"]) and str(v["value"]).strip("0.") != "" or (change(k, v) or {"direction": "same"})["direction"] != "same"), "state": METRICS[k].state, "value": v["value"], "text": show(k, v["value"]),
                "previous_text": show(k, v["previous"]) if change(k, v) else None, "change": change(k, v)} for k, v in ((k, M[k]) for k in METRICS if k in M)]
    names = {u["id"]: u["name"] for u in d["units"]}
    order = {g: i for i, g in enumerate(GROUPS)}
    obs = [{**o, "group": s["group"], "engine": s["engine"]} for s in secs for o in s["observations"]]
    rank = {"critical": 0, "warning": 1, "info": 2}
    out = {
        "id": str(r.id), "number": r.number, "code": f"H-{r.number:05d}", "kind": r.kind, "kind_label": KINDS[r.kind], "title": f"{KINDS[r.kind]}: {d['period']['label']}" if r.kind != "critical" else f"{RULES.get(r.rule, KINDS['critical'])}: {d['period']['label']}",
        "org": d["org"], "is_demo": r.is_demo, "trigger": r.trigger, "period": d["period"], "previous": d["previous"], "generated_at": r.generated_at.isoformat(), "groups": [{"key": g, "label": GROUPS[g]} for g in groups],
        "scope": {"role": ROLE_LABELS[a.role], "units": [names.get(u, "Nofaol bo‘linma") for u in a.units], "text": T("{0} uchun:").replace("{0}", T(ROLE_LABELS[a.role])) + " " + ", ".join(T(GROUPS[g]).lower() for g in groups) + (f". {T('Bo‘linmalar')}: {', '.join(names.get(u, '?') for u in a.units)}" if a.units else f". {T('Butun tashkilot')}")},
        "engine": engine_text(r, secs), "summary": [{"group": s["group"], "text": x["text"]} for s in secs for x in s["summary"]], "metrics": metrics, "observations": sorted(obs, key=lambda o: (rank[o["severity"]], order[o["group"]])),
        "recommendations": [{**x, "group": s["group"]} for s in secs for x in s["recommendations"]], "gaps": [g["text"] for g in d["gaps"] if g["group"] in a.groups],
        "source": {"digest": r.digest, "collected_at": d["source"]["collected_at"], "checks": len(d["checks"]), "counts": {k: v for k, v in (("Kamera qaydlari", d["source"]["events"] if "ops" in groups and not us else None), ("Davomat yozuvlari", d["source"]["attendance"] if "workforce" in groups and not us else None),
                                                                                                                                  ("Hujjatlar", d["source"]["documents"] if "docs" in groups and not us else None), ("Moliyaviy yozuvlar", d["source"]["entries"] if "finance" in groups else None)) if v is not None}},
        "series": {k: v for k, v in sc["series"].items() if k in ("x", "hourly") or k in ("incidents", "zone", "people", "vehicles") and "ops" in groups or k in ("present", "late") and "workforce" in groups},
    }
    if "ops" in groups:
        out["events"] = [{k: v for k, v in e.items() if k != "units"} | {"unit": ", ".join(names.get(u, "") for u in e["units"])} for e in mine(d["events"])]
        out["incidents"] = [e for e in out["events"] if e["incident"]][:12]
        out["cameras"] = [{k: v for k, v in c.items() if k != "units"} for c in mine(d["cameras"])]
        if "event" in d:
            out["event"] = d["event"] if "finance" in a.groups else {k: v for k, v in d["event"].items() if k != "exposure"}
    if "docs" in groups:
        out["discrepancies"] = [{k: v for k, v in x.items() if k != "units"} for x in mine(d["discrepancies"])]
    if "workforce" in groups:
        out["attendance"] = [{k: v for k, v in x.items() if k != "units"} for x in mine(d["attendance"])]
    if {"ops", "docs", "workforce"} & set(groups):
        cols = [k for k in ("incidents", "critical", "open", "discrepancies", "present", "late") if k in M]
        out["units"] = [{"id": u["id"], "name": u["name"], "kind": u["kind"], "metrics": {k: show(k, d["scopes"][u["id"]]["metrics"][k]["value"]) for k in cols}} for u in d["units"] if not us or u["id"] in us]
        out["unit_columns"] = [{"key": k, "label": METRICS[k].label} for k in cols]
    if "finance" in groups:
        out["finance"] = d["finance"]
    if "payroll" in groups:
        out["payroll"] = d["payroll"]
    return out


ICON = {"daily": "📊", "weekly": "📈", "monthly": "🗓", "critical": "🔴", "financial": "💰", "warehouse": "🏬", "workforce": "👥"}


def telegram(v: dict, limit: int = 900, lang: str = "uz") -> str:
    """Qisqa xulosa, v bilan bir tilda. Raqamlar xuddi shu ko'rinishdan olinadi, to'liq hisobot saytda va PDF ilovada."""
    M = {x["key"]: x for x in v["metrics"]}
    has = lambda *k: all(x in M for x in k)  # noqa: E731
    say = lambda s: T(s, lang)  # noqa: E731
    head = [f"{'DEMO · ' if v['is_demo'] else ''}{ICON[v['kind']]} {v['title']}", v["org"] + (f" · {', '.join(v['scope']['units'])}" if v["scope"]["units"] else "")]
    rows = []
    if v["kind"] != "critical":
        if has("incidents", "critical", "open"):
            rows.append(say(f"Hodisalar: {M['incidents']['text']}, kritik {M['critical']['text']}, ochiq {M['open']['text']}"))
        if has("cameras_active", "cameras_offline"):
            rows.append(say(f"Kameralar: {M['cameras_active']['text']} ishlayapti, {M['cameras_offline']['text']} aloqasiz"))
        if has("present", "late", "absent"):
            rows.append(say(f"Davomat: {M['present']['text']}, kechikish {M['late']['text']}, kelmagan {M['absent']['text']}"))
        if has("discrepancies"):
            rows.append(say(f"Hujjatdan farq: {M['discrepancies']['text']}"))
        if has("revenue", "expenses", "net"):
            rows += [say(f"Daromad: {M['revenue']['text']}"), say(f"Xarajat: {M['expenses']['text']}"), say(f"Natija: {M['net']['text']}")]
        if has("mtd_net"):
            rows.append(say(f"Oy boshidan natija: {M['mtd_net']['text']}"))
        if has("payroll_total"):
            rows.append(say(f"Ish haqi: {M['payroll_total']['text']}"))
    picked = [o["text"] for o in v["observations"] if o["severity"] != "info"][:2]
    tail = [say("Signal aybning isboti emas. Qarorni inson chiqaradi.")] if v["kind"] == "critical" else [say("Raqamlar tizim yozuvlaridan. Tavsiyalarni inson ko‘rib chiqadi.")]
    summary = [s["text"] for s in v["summary"] if v["kind"] == "critical" or s["group"] in ("ops", "workforce", "payroll") or not has("revenue")][:3]
    advice = [r["text"] for r in v["recommendations"]]
    for n_obs, n_sum, n_rec in ((2, 3, 2), (2, 2, 1), (1, 2, 1), (1, 1, 1), (0, 1, 0)):
        body = [*head, "", " ".join(summary[:n_sum]), *(["", *rows] if rows else []), *(["", *[f"• {o}" for o in picked[:n_obs]]] if picked[:n_obs] else []), *(["", f"{say('Tavsiya')}:", *[f"→ {x}" for x in advice[:n_rec]]] if advice[:n_rec] else []), "", *tail]
        text = "\n".join(body)
        if len(text) <= limit:
            return text
    return text[:limit]


def stamp(v: dict) -> str:
    from datetime import datetime
    return fmt(datetime.fromisoformat(v["generated_at"]))

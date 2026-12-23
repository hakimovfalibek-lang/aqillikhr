"""Excel hisobot: har mavzu alohida varaqda, filtrlar, formatlar va qayta tekshiruv formulalari bilan. Ko'rish ruxsati yo'q varaq umuman yaratilmaydi."""
import io
from datetime import date, datetime
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from ...i18n import _ as T, current
from ...timeutil import local
from . import labels as L
from .collect import MAX_ROWS
from .schema import METRICS

NAVY, DEMO = "0B1220", "8A5A00"
MONEY, NUM, HOURS, DATE, STAMP = "money", "#,##0", "hours", "DD.MM.YYYY", "DD.MM.YYYY HH:MM"
UNITS = {"uz": ('#,##0" so‘m"', '#,##0.0" soat"'), "ru": ('#,##0" сум"', '#,##0.0" ч"'), "en": ('#,##0" UZS"', '#,##0.0" h"')}


def _t(iso: str | None):
    return local(datetime.fromisoformat(iso)).replace(tzinfo=None) if iso else None


def _put(ws, r: int, c: int, v, f: str | None = None, formula: bool = False, **st) -> None:
    if isinstance(v, str) and not formula:
        v = T(v)
    x = ws.cell(r, c, v)
    if isinstance(v, str) and not formula:
        x.data_type = "s"      # "=" bilan boshlangan matn formula bo'lib ketmasin
    if f:
        x.number_format = UNITS[current()][f == HOURS] if f in (MONEY, HOURS) else f
    for k, y in st.items():
        setattr(x, k, y)


def _sheet(wb: Workbook, v: dict, name: str, cols: list[tuple[str, int, str | None]], rows: list[list], sums: tuple[int, ...] = (), note: str | None = None):
    name = T(name)[:31]
    ws = wb.create_sheet(name)
    _put(ws, 1, 1, f"{'DEMO. ' if v['is_demo'] else ''}{name}, {v['period']['label']}", font=Font(bold=True, size=13, color=DEMO if v["is_demo"] else "111A2B"))
    _put(ws, 2, 1, note or v["org"], font=Font(color="5F6C82"))
    h = 4
    for j, (t, w, _) in enumerate(cols, 1):
        _put(ws, h, j, t, font=Font(bold=True, color="FFFFFF"), fill=PatternFill("solid", fgColor=NAVY), alignment=Alignment(wrap_text=True, vertical="center"))
        ws.column_dimensions[get_column_letter(j)].width = w
    for i, r in enumerate(rows, h + 1):
        for j, x in enumerate(r, 1):
            _put(ws, i, j, x, cols[j - 1][2], alignment=Alignment(vertical="top", wrap_text=isinstance(x, str) and len(x) > 40))
    last = h + max(len(rows), 1)
    if not rows:
        _put(ws, h + 1, 1, "Bu davrda yozuv yo‘q")
    if sums and rows:
        _put(ws, last + 1, 1, "Jami", font=Font(bold=True))
        for j in sums:
            a = get_column_letter(j)
            _put(ws, last + 1, j, f"=SUBTOTAL(109,{a}{h + 1}:{a}{last})", cols[j - 1][2], formula=True, font=Font(bold=True))
    ws.auto_filter.ref = f"A{h}:{get_column_letter(len(cols))}{last}"
    ws.freeze_panes = ws.cell(h + 1, 1)
    ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    return ws, h + 1, last


def _val(m: dict):
    return m["value"] if m["unit"] == "text" or m["value"] is None else Decimal(str(m["value"]))


FMT = {"money": MONEY, "hours": HOURS, "count": NUM, "text": None}


def build(v: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = T("Xulosa")
    checks: dict[str, str] = {}
    rng = lambda sh, col, a, b: f"'{T(sh)[:31]}'!${col}${a}:${col}${b}"  # noqa: E731
    D = Decimal
    if f := v.get("finance"):
        whole = f["entries_total"] == len(f["entries"])
        for key, kind, name in (("revenue", "income", "Daromad"), ("expenses", "expense", "Xarajat")):
            rows = [[e["code"], date.fromisoformat(e["date"]), e["category"], e["description"], e["units"], D(e["amount"])] for e in f["entries"] if e["kind"] == kind]
            _, a, b = _sheet(wb, v, name, [("Raqam", 11, None), ("Sana", 12, DATE), ("Turkum", 24, None), ("Tavsif", 46, None), ("Bo‘linma", 28, None), ("Summa", 20, MONEY)], rows, (6,), "Faqat tasdiqlangan yozuvlar")
            if whole:
                checks[key] = f"SUM({rng(name, 'F', a, b)})"
        fin = {u["id"]: u for u in f["units"]}
    else:
        fin = {}
    ops = {u["id"]: u for u in v.get("units", [])}
    kinds = {"workshop": "Sexlar", "warehouse": "Omborlar"}
    for kind, name in kinds.items():
        ids = [u["id"] for u in (v.get("finance", {}).get("units") or v.get("units") or []) if u["kind"] == kind]
        if not ids:
            continue
        cols: list = [("Bo‘linma", 28, None)]
        if fin:
            cols += [("Daromad", 20, MONEY), ("Operatsion xarajat", 20, MONEY), ("Ish haqi", 18, MONEY), ("Zarar", 16, MONEY), ("Xarajat jami", 20, MONEY), ("Natija", 20, MONEY), ("Oldingi natija", 20, MONEY)]
        oc = v.get("unit_columns", []) if ops else []
        cols += [(c["label"], 15, NUM) for c in oc]
        rows = []
        for i in ids:
            r: list = [(fin.get(i) or ops[i])["name"]]
            if fin:
                u = fin[i]
                r += [D(u["revenue"]), D(u["operating"]), D(u["payroll"]), D(u["losses"]), D(u["expenses"]), D(u["net"]), D(u["previous_net"]) if v["finance"]["comparable"] else None]
            r += [D(ops[i]["metrics"][c["key"]].replace("\u00a0", "").replace(",", ".")) if i in ops else None for c in oc]
            rows.append(r)
        w, a, b = _sheet(wb, v, name, cols, rows, tuple(range(2, 8)) if fin else ())
        if fin:
            w.conditional_formatting.add(f"G{a}:G{b}", CellIsRule(operator="lessThan", formula=["0"], font=Font(color="C81E1E")))
    if p := v.get("payroll"):
        old = any(e.get("method", "hourly") == "hourly" for e in p["employees"])     # 2.2 gacha: soatbay davr yoki eski hisobot nusxasi
        rows = [[e["period"], e["code"], e["name"], e["position"] or "", D(str(e["days"])), e.get("norm"), e.get("rate") or "—", D(e["base"]), *([D(e["overtime"])] if old else []), D(e["bonus"]), D(e["deduction"]), D(e["total"])] for e in p["employees"]]
        state = {x["name"]: x["status"] for x in p["periods"]}
        note = "Qoralama davr bor, yakuniy hujjat emas" if "draft" in state.values() else None
        _, a, b = _sheet(wb, v, "Ish haqi", [("Davr", 18, None), ("Kod", 10, None), ("Xodim", 28, None), ("Lavozim", 22, None), ("Ishlangan kun", 12, "0.0"), ("Reja, kun", 11, NUM), ("Kunlik stavka", 18, None), ("Asosiy", 18, MONEY), *([("Qo‘shimcha uchun", 18, MONEY)] if old else []), ("Bonus", 16, MONEY), ("Ushlanma", 16, MONEY), ("Jami", 20, MONEY)], rows, (8, 9, 10, 11, 12)[:5 if old else 4], note)
        if rows:
            checks["payroll_total"] = f"SUM({rng('Ish haqi', 'L' if old else 'K', a, b)})"
    if "attendance" in v:
        rows = [[e["code"], e["name"], e["position"] or "", e["days"], e["late"], e["late_minutes"], e["absent"], D(e["regular_minutes"]) / 60, D(e["overtime_minutes"]) / 60] for e in v["attendance"]]
        _, a, b = _sheet(wb, v, "Davomat", [("Kod", 10, None), ("Xodim", 28, None), ("Lavozim", 22, None), ("Kelgan kun", 12, NUM), ("Kechikish", 12, NUM), ("Kechikish, daqiqa", 13, NUM), ("Kelmagan", 12, NUM), ("Soat", 14, HOURS), ("Qo‘shimcha", 14, HOURS)], rows, (4, 5, 6, 7, 8, 9))
        checks |= {"present": f"SUM({rng('Davomat', 'D', a, b)})", "late": f"SUM({rng('Davomat', 'E', a, b)})", "absent": f"SUM({rng('Davomat', 'G', a, b)})"}
    if "events" in v:
        whole = not len(v["events"]) >= MAX_ROWS
        cols = [("№", 9, NUM), ("Vaqt", 17, STAMP), ("Turi", 22, None), ("Nomi", 34, None), ("Kamera", 24, None), ("Bo‘linma", 24, None), ("Daraja", 18, None), ("Holat", 17, None), ("Hujjat", 18, None), ("Izoh", 20, None)]
        line = lambda e: [e["number"], _t(e["at"]), L.CATEGORY.get(e["category"], e["category"]), e["title"], e["camera"], e["unit"], L.SEVERITY[e["severity"]], L.STATUS[e["status"]] if e["incident"] else "—", L.RECON[e["recon"]], "Demo simulyatsiya" if e["simulated"] else ""]  # noqa: E731
        evs = sorted(v["events"], key=lambda e: e["at"])
        _, a, b = _sheet(wb, v, "Kamera qaydlari", cols, [line(e) for e in evs])
        if whole:
            checks |= {"zone": f'COUNTIF({rng("Kamera qaydlari", "C", a, b)},"{T(L.CATEGORY["zone_breach"])}")', "vehicles": f'COUNTIF({rng("Kamera qaydlari", "C", a, b)},"{T(L.CATEGORY["vehicle_detected"])}")'}
        w, a, b = _sheet(wb, v, "Hodisalar", cols, [line(e) for e in evs if e["incident"]], (), "Tekshiruv talab qiladigan hodisalar. Signal aybning isboti emas")
        w.conditional_formatting.add(f"G{a}:G{b}", CellIsRule(operator="equal", formula=[f'"{T(L.SEVERITY["critical"])}"'], font=Font(color="C81E1E", bold=True)))
        if whole:
            checks |= {"incidents": f"COUNT({rng('Hodisalar', 'A', a, b)})", "critical": f'COUNTIF({rng("Hodisalar", "G", a, b)},"{T(L.SEVERITY["critical"])}")'}
    rows = [["Kuzatuv", o["text"], o["evidence"]["label"], o["evidence"]["current"], o["evidence"]["previous"] or "—", o["evidence"]["diff"] or "—", o["evidence"]["pct"] or "—", o["evidence"]["period"], ", ".join(r["label"] for r in o["evidence"]["refs"])] for o in v["observations"]]
    rows += [["Tavsiya", r["text"], r["because"], "", "", "", "", "", ""] for r in v["recommendations"]]
    _sheet(wb, v, "AI kuzatuvlari", [("Turi", 12, None), ("Matn", 62, None), ("Asos", 26, None), ("Hozir", 20, None), ("Oldin", 20, None), ("Farq", 20, None), ("O‘zgarish", 12, None), ("Davr", 26, None), ("Manba hodisalar", 30, None)], rows, (), v["engine"]["text"])

    # Xulosa: nusxadagi raqam va varaqlardan qayta hisob yonma-yon
    for i, x in enumerate((v["title"], v["org"] + (T(". DEMO: haqiqiy korxona natijasi emas") if v["is_demo"] else ""), f"{v['code']}, {T('tuzilgan')}: {_t(v['generated_at']):%d.%m.%Y %H:%M} ({T('Toshkent')}). {v['scope']['text']}"), 1):
        _put(ws, i, 1, x, font=Font(bold=i == 1, size=15 if i == 1 else 10, color=DEMO if i == 2 and v["is_demo"] else "111A2B" if i == 1 else "5F6C82"))
    r = 5
    for g in v["groups"]:
        t = " ".join(x["text"] for x in v["summary"] if x["group"] == g["key"])
        if t:
            _put(ws, r, 1, f"{g['label']}: {t}", alignment=Alignment(wrap_text=True, vertical="top"))
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=7)
            ws.row_dimensions[r].height = 15 * (len(t) // 125 + 1) + 3
            r += 1
    r += 1
    for j, (t, w) in enumerate((("Ko‘rsatkich", 40), (v["period"]["label"][:40], 24), (v["previous"]["label"][:40], 24), ("Farq", 22), ("O‘zgarish", 12), ("Varaqdan qayta hisob", 22), ("Mosligi", 12)), 1):
        _put(ws, r, j, t, font=Font(bold=True, color="FFFFFF"), fill=PatternFill("solid", fgColor=NAVY), alignment=Alignment(wrap_text=True, vertical="center"))
        ws.column_dimensions[get_column_letter(j)].width = w
    ws.freeze_panes = ws.cell(r + 1, 1)
    first, same, diff = r + 1, T("mos"), T("FARQ")
    for m in v["metrics"]:
        r += 1
        f_, c = FMT[METRICS[m["key"]].unit], m["change"]
        _put(ws, r, 1, m["label"])
        _put(ws, r, 2, _val(m), f_, font=Font(bold=True), alignment=Alignment(horizontal="right"))
        if c:
            _put(ws, r, 3, D(str(m["value"])) - D(c["diff"]), f_)
            _put(ws, r, 4, f"=B{r}-C{r}", f_, formula=True)
            _put(ws, r, 5, f'=IF(C{r}=0,"",D{r}/ABS(C{r}))', "0.0%", formula=True)
        if m["key"] in checks:
            _put(ws, r, 6, "=" + checks[m["key"]], f_, formula=True)
            _put(ws, r, 7, f'=IF(ABS(B{r}-F{r})<0.005,"{same}","{diff}")', formula=True)
    ws.auto_filter.ref = f"A{first - 1}:G{r}"
    ws.conditional_formatting.add(f"G{first}:G{r}", CellIsRule(operator="equal", formula=[f'"{diff}"'], font=Font(color="C81E1E", bold=True)))
    r += 2
    for t in ("Manba va cheklovlar", *v["gaps"], f"Nusxa izi: {v['source']['digest']}"):
        _put(ws, r, 1, t, font=Font(bold=t == "Manba va cheklovlar", color="3A465A"), alignment=Alignment(wrap_text=True, vertical="top"))
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=7)
        r += 1
    wb.calculation.fullCalcOnLoad = True
    wb.properties.title, wb.properties.creator = v["title"], "Aqillik HR"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()

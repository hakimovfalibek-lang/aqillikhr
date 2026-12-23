import io
from decimal import Decimal
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .. import models as m
from ..config import BASE_DIR
from ..i18n import _ as T, current
from ..timeutil import fmt, now
from .payroll import tidy

_assets = BASE_DIR / "app" / "assets"
pdfmetrics.registerFont(TTFont("Aq", str(_assets / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("Aq-Bold", str(_assets / "DejaVuSans-Bold.ttf")))
STATUS = {"draft": "Qoralama", "finalized": "Yakunlangan"}
NAVY = "101B35"


def som(x: Decimal) -> str:
    return f"{x:,.0f}" if current() == "en" else f"{x:,.0f}".replace(",", " ")


def hours(mins: int) -> Decimal:
    return (Decimal(mins) / 60).quantize(Decimal("0.01"))


def _put(ws, row: int, col: int, value, **style) -> None:
    c = ws.cell(row, col, T(value) if isinstance(value, str) else value)
    if isinstance(value, str):
        c.data_type = "s"  # "=..." bilan boshlangan matn formula bo'lib ketmasin (CSV/XLSX injection)
    for k, v in style.items():
        setattr(c, k, v)


def table_xlsx(title: str, meta: list[str], headers: list[str], rows: list[list], widths: list[int],
               money_cols: set[int] = frozenset(), total: list | None = None) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = T("Hisobot")
    _put(ws, 1, 1, title, font=Font(bold=True, size=14))
    for i, line in enumerate(meta, 2):
        _put(ws, i, 1, line, font=Font(color="5B6577"))
    h = len(meta) + 3
    for j, name in enumerate(headers, 1):
        _put(ws, h, j, name, font=Font(bold=True, color="FFFFFF"), fill=PatternFill("solid", fgColor=NAVY),
             alignment=Alignment(wrap_text=True, vertical="center"))
        ws.column_dimensions[get_column_letter(j)].width = widths[j - 1]
    for i, row in enumerate(rows + ([total] if total else []), h + 1):
        bold = Font(bold=True) if total and i == h + 1 + len(rows) else Font()
        for j, v in enumerate(row, 1):
            _put(ws, i, j, v, font=bold)
            if j in money_cols:
                ws.cell(i, j).number_format = "# ##0"
    ws.freeze_panes = ws.cell(h + 1, 1)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


PAY_HEAD = ["Kod", "Xodim", "Lavozim", "Reja, kun", "To‘liq kun", "Yarim kun", "Ishlangan kun", "Kunlik stavka, so‘m", "Asosiy, so‘m", "Bonus, so‘m", "Ushlanma, so‘m", "Jami, so‘m"]
# 2.2 gacha yakunlangan davrlar o'z formulasi (soatbay) bilan chiqadi
OLD_HEAD = ["Kod", "Xodim", "Lavozim", "Kun", "Soat", "Qo‘shimcha soat", "Stavka, so‘m/soat", "Asosiy, so‘m", "Qo‘shimcha, so‘m", "Bonus, so‘m", "Ushlanma, so‘m", "Jami, so‘m"]


def num(x: Decimal) -> str:
    """19 yoki 19,5"""
    s = str(tidy(x))
    return s if current() == "en" else s.replace(".", ",")


def _rates(r: m.PayrollRecord) -> str:
    return " / ".join(dict.fromkeys(som(Decimal(x["rate"])) for x in r.rates)) or "—"


def _totals(p: m.PayrollPeriod) -> dict[str, Decimal]:
    keys = ("base_amount", "overtime_amount", "bonus_amount", "deduction_amount", "total_amount")
    return {k: sum((getattr(r, k) for r in p.records), Decimal(0)) for k in keys}


def _meta(org: m.Organization, p: m.PayrollPeriod) -> list[str]:
    lines = [T(f"{org.name}{' — DEMO MA’LUMOTLAR' if org.is_demo else ''}"),
             f"{T('Davr')}: {p.start_date:%d.%m.%Y} – {p.end_date:%d.%m.%Y} · {T('Holat')}: {T(STATUS[p.status])}" + (f" · {T('Soatbay hisob (2.2 gacha), qo‘shimcha soat')} ×{p.overtime_multiplier.normalize():f}" if p.method == "hourly" else f" · {T('Kunbay hisob')}"),
             f"Hisoblangan: {fmt(p.calculated_at)} · Chiqarilgan: {fmt(now())} (Toshkent vaqti)"]
    if p.status == "draft":
        lines.append("Bu qoralama. Yakuniy hujjat emas.")
    return lines


def _cells(p: m.PayrollPeriod, r: m.PayrollRecord) -> list:
    """Pul ustunlarigacha bo'lgan qism."""
    if p.method == "hourly":
        return [r.employee_code, r.employee_name, r.position or "", num(r.days_worked), hours(r.regular_minutes), hours(r.overtime_minutes), _rates(r), r.base_amount, r.overtime_amount, r.bonus_amount, r.deduction_amount, r.total_amount]
    return [r.employee_code, r.employee_name, r.position or "", r.norm_days, r.full_days, r.half_days, r.days_worked, _rates(r), r.base_amount, r.bonus_amount, r.deduction_amount, r.total_amount]


def _sum_row(p: m.PayrollPeriod) -> list:
    t = _totals(p)
    money = [t["base_amount"], *([t["overtime_amount"]] if p.method == "hourly" else []), t["bonus_amount"], t["deduction_amount"], t["total_amount"]]
    return ["", "JAMI", *[""] * (len(PAY_HEAD) - 2 - len(money)), *money]


def payroll_xlsx(org: m.Organization, p: m.PayrollPeriod) -> bytes:
    rows = [_cells(p, r) for r in p.records]
    old = p.method == "hourly"
    for x in rows:                       # bitta stavka bo'lsa, katakda matn emas, son tursin
        x[6 if old else 7] = Decimal(x[6 if old else 7].replace(" ", "").replace(",", "")) if "/" not in x[6 if old else 7] and x[6 if old else 7] != "—" else x[6 if old else 7]
    return table_xlsx(f"Ish haqi vedomosti — {p.name}", _meta(org, p), OLD_HEAD if old else PAY_HEAD, rows, [10, 28, 20, 9, 10, 12, 16, 18, 16, 14, 14, 18], {7, 8, 9, 10, 11, 12} if old else {8, 9, 10, 11, 12}, _sum_row(p))


def payroll_pdf(org: m.Organization, p: m.PayrollPeriod) -> bytes:
    base = ParagraphStyle("b", fontName="Aq", fontSize=7.5, leading=9.5)
    right = ParagraphStyle("r", parent=base, alignment=2)
    head = ParagraphStyle("h", parent=base, fontName="Aq-Bold", textColor=colors.white)
    bold = ParagraphStyle("bold", parent=right, fontName="Aq-Bold")

    def P(x: object, st=base) -> Paragraph:
        return Paragraph(escape(T(str(x))), st)

    old, first = p.method == "hourly", 7 if p.method == "hourly" else 8     # birinchi pul ustuni
    strong = ParagraphStyle("t", parent=base, fontName="Aq-Bold")
    say = lambda i, v: som(v) if i >= first and isinstance(v, Decimal) else num(v) if isinstance(v, Decimal) else v if v != "" else "—"  # noqa: E731
    data = [[P(h, head) for h in (OLD_HEAD if old else PAY_HEAD)]]
    for r in p.records:
        x = _cells(p, r)
        data.append([P(say(i, v), base if i < 3 else bold if i == len(x) - 1 else right) for i, v in enumerate(x)])
    data.append([P(som(v), bold) if isinstance(v, Decimal) else P(v, strong) for v in _sum_row(p)])
    tbl = Table(data, repeatRows=1, colWidths=[x * mm for x in ((15, 42, 30, 11, 15, 20, 24, 25, 25, 22, 22, 26) if old else (15, 44, 34, 13, 14, 14, 18, 27, 27, 22, 22, 27))])
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#" + NAVY)), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBELOW", (0, 1), (-1, -2), 0.4, colors.HexColor("#DCE2EC")), ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#EEF3FB")),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    story = [Paragraph(escape(T(f"Ish haqi vedomosti — {p.name}")), ParagraphStyle("t1", fontName="Aq-Bold", fontSize=15, leading=20))]
    story += [P(x) for x in _meta(org, p)] + [Spacer(1, 5 * mm), tbl, Spacer(1, 12 * mm)]
    story.append(P("Direktor: ____________________        Bosh hisobchi: ____________________        Sana: ______________"))
    out = io.BytesIO()

    def footer(canvas, doc) -> None:
        canvas.setFont("Aq", 7)
        canvas.setFillColor(colors.HexColor("#5B6577"))
        canvas.drawString(14 * mm, 8 * mm, "Aqillik HR")
        canvas.drawRightString(landscape(A4)[0] - 14 * mm, 8 * mm, T(f"{doc.page}-bet"))

    SimpleDocTemplate(out, pagesize=landscape(A4), leftMargin=10 * mm, rightMargin=10 * mm, topMargin=12 * mm, bottomMargin=14 * mm,
                      title=T(f"Ish haqi vedomosti — {p.name}"), author=org.name).build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()

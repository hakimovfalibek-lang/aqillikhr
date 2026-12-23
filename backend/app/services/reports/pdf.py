"""Brendli PDF hisobot. Kirish: view.view() natijasi, ya'ni faqat shu odam ko'rishi mumkin bo'lgan qism."""
import io
from datetime import datetime
from decimal import Decimal
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import BaseDocTemplate, CondPageBreak, Flowable, Frame, KeepTogether, PageTemplate, Paragraph, Spacer, Table, TableStyle

from ...config import BASE_DIR, get_settings
from ...i18n import _ as T_, current, number
from ...timeutil import fmt
from . import labels as L
from .schema import group_digits

_a = BASE_DIR / "app" / "assets"
for _n, _f in (("On", "Onest-Regular.ttf"), ("On-B", "Onest-SemiBold.ttf"), ("Sofia", "SofiaSansCondensed-Bold.ttf")):
    pdfmetrics.registerFont(TTFont(_n, str(_a / _f)))
C = colors.HexColor
NAVY, INK, INK2, INK3, LINE, SOFT = C("#0B1220"), C("#111A2B"), C("#3A465A"), C("#5F6C82"), C("#D9DFE9"), C("#F3F6FB")
BLUE, RED, AMBER, GREEN, REV, EXP, CYAN = C("#2563EB"), C("#C81E1E"), C("#A35A00"), C("#0B7A55"), C("#0E9F6E"), C("#EA580C"), C("#0E8FA8")
SEV = {"critical": RED, "warning": AMBER, "info": BLUE}
W, M = A4[0], 16 * mm
CW = W - 2 * M
S = {k: ParagraphStyle(k, fontName=f, fontSize=s, leading=ld, textColor=c, **kw) for k, f, s, ld, c, kw in (
    ("h2", "Sofia", 15, 18, INK, {"spaceBefore": 13, "spaceAfter": 5}), ("h3", "On-B", 9.2, 12, INK, {"spaceBefore": 7, "spaceAfter": 3}), ("p", "On", 9.2, 13.4, INK2, {}), ("lead", "On", 10.6, 15.6, INK, {"spaceAfter": 3}),
    ("small", "On", 7.6, 10.6, INK3, {}), ("cell", "On", 7.9, 10.4, INK2, {}), ("cellb", "On-B", 7.9, 10.4, INK, {}), ("r", "On", 7.9, 10.4, INK2, {"alignment": 2}), ("rb", "On-B", 7.9, 10.4, INK, {"alignment": 2}),
    ("th", "On-B", 7.4, 9.6, INK3, {}), ("thr", "On-B", 7.4, 9.6, INK3, {"alignment": 2}), ("kl", "On", 7.6, 9.8, INK3, {}), ("kv", "Sofia", 18, 20, INK, {}), ("kvm", "Sofia", 14.5, 20, INK, {}), ("ob", "On-B", 9.4, 13, INK, {}))}


def P(x: object, st: str = "p", color=None) -> Paragraph:
    t = escape(T_(str(x)))
    return Paragraph(f'<font color="{color.hexval().replace("0x", "#")}">{t}</font>' if color else t, S[st])


def at(iso: str | None, f: str = "%d.%m.%Y %H:%M") -> str:
    return fmt(datetime.fromisoformat(iso), f) if iso else "—"


def table(head: list[str], rows: list[list], widths: list[float], right: set[int] = frozenset()) -> Table:
    data = [[P(h, "thr" if i in right else "th") for i, h in enumerate(head)]] + [[c if isinstance(c, Flowable) else P(c, "r" if i in right else "cell") for i, c in enumerate(r)] for r in rows]
    k = CW / sum(widths)
    t = Table(data, repeatRows=1, colWidths=[w * k for w in widths])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, 0), 0.8, INK3), ("LINEBELOW", (0, 1), (-1, -1), 0.35, LINE), ("LEFTPADDING", (0, 0), (0, -1), 0), ("RIGHTPADDING", (-1, 0), (-1, -1), 0),
                           ("TOPPADDING", (0, 0), (-1, -1), 3.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.6)]))
    return t


class Bars(Flowable):
    """Ustunli diagramma: bitta o'q, qiymat yozuvi faqat kerakli joyda."""

    def __init__(self, x: list[str], series: list[tuple[str, list[float], object]], h: float = 38 * mm, w: float = CW, every: int = 1, fmt_v=lambda v: dig(Decimal(str(v)))):
        super().__init__()
        self.x, self.s, self.width, self.height, self.every, self.f = x, series, w, h, every, fmt_v

    def draw(self) -> None:
        c, top, bot = self.canv, self.height - (12 if len(self.s) > 1 else 4), 11
        mx = max((max(v) for _, v, _ in self.s), default=0) or 1
        if len(self.s) > 1:
            lx = 0
            for name, _, col in self.s:
                c.setFillColor(col)
                c.rect(lx, self.height - 7, 6, 6, stroke=0, fill=1)
                c.setFillColor(INK2)
                c.setFont("On", 7.6)
                c.drawString(lx + 9, self.height - 6.5, name)
                lx += 9 + c.stringWidth(name, "On", 7.6) + 14
        c.setStrokeColor(LINE)
        c.setLineWidth(0.7)
        c.line(0, bot, self.width, bot)
        n, k = len(self.x), len(self.s)
        slot = self.width / n
        bw = min(16, (slot * 0.72 - (k - 1)) / k)
        for i, lab in enumerate(self.x):
            x0 = i * slot + (slot - (bw * k + (k - 1))) / 2
            for j, (_, v, col) in enumerate(self.s):
                hh = (top - bot - 9) * v[i] / mx
                if v[i] > 0:
                    c.setFillColor(col)
                    c.rect(x0 + j * (bw + 1), bot, bw, max(hh, 0.8), stroke=0, fill=1)
                    if k == 1 and (n <= 14 or v[i] == mx) or k > 1 and n <= 6:
                        c.setFillColor(INK2)
                        c.setFont("On", 6.4)
                        c.drawCentredString(x0 + j * (bw + 1) + bw / 2, bot + hh + 2.4, self.f(v[i]))
            if i % self.every == 0:
                c.setFillColor(INK3)
                c.setFont("On", 6.6)
                c.drawCentredString(i * slot + slot / 2, 2, lab)


def dig(x: Decimal) -> str:
    return number(group_digits(x), current())


def _q(x: str | None) -> str:
    return dig(Decimal(x)) if x is not None else "—"


def _mln(v: float) -> str:
    return dig((Decimal(str(v)) / 1_000_000).quantize(Decimal("0.1")))


def pct(c: dict) -> str:
    return ("−" if c["direction"] == "down" else "+" if c["direction"] == "up" else "") + c["pct_text"] if c["pct_text"] else "—"


def _kpis(ms: list[dict]) -> Table:
    n, cells = 4, []
    for m in ms:
        c = m["change"]
        if c and c["direction"] != "same":
            col = GREEN if c["good"] else RED if c["good"] is False else INK3
            sub = P(c["diff_text"] + T_(", oldin {0}").replace("{0}", m["previous_text"]), "small", col)
        else:
            sub = P("o‘zgarmagan" if c else "hozirgi holat" if m["state"] else "taqqoslanmagan", "small")
        cells.append([P(m["label"], "kl"), P(m["text"], "kvm" if len(m["text"]) > 11 else "kv"), sub])
    cells += [""] * (-len(cells) % n)
    t = Table([cells[i:i + n] for i in range(0, len(cells), n)], colWidths=[CW / n] * n)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), SOFT), ("INNERGRID", (0, 0), (-1, -1), 3, colors.white), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    return t


def build(v: dict) -> bytes:
    """v allaqachon tanlangan tilda (view.view), bu yerdagi doimiy matnlar ham i18n.current() tilida chiqadi."""
    url = get_settings().public_url.rstrip("/")
    T = {m["key"]: m for m in v["metrics"]}
    G = {g["key"]: g["label"] for g in v["groups"]}
    st: list = []
    num = iter(range(1, 20))
    sec = lambda t: [CondPageBreak(34 * mm), P(f"{next(num)}. {T_(t)}", "h2")]  # noqa: E731
    ev_link = lambda e: Paragraph(f'<link href="{url}/hodisalar/{e["id"]}"><font color="#1D4ED8">№{e["number"]}</font></link>', S["cell"])  # noqa: E731

    if v["is_demo"]:
        d = Table([[P("DEMO HISOBOT. Raqamlar namoyish uchun kiritilgan yozuvlardan olingan, haqiqiy korxona natijasi emas.", "ob", AMBER)]], colWidths=[CW])
        d.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), C("#FFF6E3")), ("LINEBEFORE", (0, 0), (0, -1), 3, C("#E09A17")), ("LEFTPADDING", (0, 0), (-1, -1), 9), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        st += [d, Spacer(1, 2 * mm)]
    # 1
    st += sec("Qisqa xulosa")
    for g in G:
        t = " ".join(x["text"] for x in v["summary"] if x["group"] == g)
        if t:
            st.append(Paragraph((f'<font name="On-B">{escape(G[g])}.</font> ' if len(G) > 1 else "") + escape(t), S["lead"]))
    st.append(P(v["engine"]["text"], "small"))
    if e := v.get("event"):
        rows = [("Hodisa", f"№{e['number']}, {T_(e['title'])}"), ("Joy", ", ".join(x for x in (e["place"], e["camera"], e["zone"]) if x)), ("Vaqt", at(e["at"], "%d.%m.%Y %H:%M:%S")), ("Tavsif", e["description"]), ("Qoida", "; ".join(T_(x) for x in e["rules"]) or "—")]
        if e.get("recon_summary"):
            rows.append(("Hujjat", e["recon_summary"]))
        if e.get("exposure"):
            rows.append(("Ehtimoliy xavf", T_(f"{group_digits(Decimal(e['exposure']))} so‘m (baho, xarajat emas)")))
        st += [Spacer(1, 3 * mm), table(["Ma’lumot", ""], [[P(a, "cellb"), b] for a, b in rows], [22, 100])]
    # 2
    kp = [m for m in v["metrics"] if m["kpi"]] if v["kind"] != "critical" else []
    if kp:
        st += [*sec("Asosiy ko‘rsatkichlar"), P(T_("Taqqoslash davri: {0}").replace("{0~}", "{0}").replace("{0}", v["previous"]["label"]), "small"), Spacer(1, 1.5 * mm), _kpis(kp)]
    # 3
    if "events" in v and v["kind"] != "critical":
        st += sec("Muhim hodisalar")
        s = v["series"]
        if sum(s["incidents"]):
            st.append(KeepTogether([P("Hodisalar soni, soat bo‘yicha" if s["hourly"] else "Hodisalar soni, kun bo‘yicha", "h3"), Bars(s["x"], [(T_("Hodisalar"), s["incidents"], BLUE)], 30 * mm, every=3 if s["hourly"] else max(1, len(s["x"]) // 10))]))
        if v["incidents"]:
            st.append(table(["№", "Vaqt", "Hodisa", "Kamera", "Daraja", "Holat"], [[ev_link(e), at(e["at"], "%d.%m %H:%M"), T_(e["title"]) + (" " + T_("(demo simulyatsiya)") if e["simulated"] else ""), e["camera"], P(L.SEVERITY[e["severity"]], "cell", SEV[e["severity"]]), L.STATUS[e["status"]]] for e in v["incidents"]], [12, 20, 46, 32, 28, 24]))
            total = int(T["incidents"]["value"])
            if total > len(v["incidents"]):
                st.append(P(f"Jami {total} ta hodisadan eng muhim {len(v['incidents'])} tasi. To‘liq ro‘yxat Excel faylida va saytda.", "small"))
        else:
            st.append(P("Bu davrda tekshiruv talab qiladigan hodisa yo‘q."))
        if v.get("discrepancies"):
            st += [P("Hujjatdan farqlar", "h3"), table(["№", "Vaqt", "Mahsulot", "Kuzatildi", "Hujjatda", "Hujjat"], [[ev_link(x), at(x["at"], "%d.%m %H:%M"), x["product"] or "—", _q(x["observed"]), _q(x["documented"]), x["document"] or L.RECON[x["recon"]]] for x in v["discrepancies"][:10]], [12, 20, 24, 18, 18, 40], {3, 4})]
        if v["cameras"]:
            st += [P("Kameralar holati", "h3"), P("; ".join(f"{c['name']}: {T_(L.CAMERA.get(c['state'], c['state'])).lower()}" for c in v["cameras"]) + ".")]
    # 4
    if "finance" in v or "payroll" in v:
        st += sec("Moliyaviy xulosa")
        if f := v.get("finance"):
            money = lambda x: dig(Decimal(x))  # noqa: E731
            st.append(table(["Ko‘rsatkich, so‘m", v["period"]["label"], "Oldingi davr", "Farq"], [[P(T[k]["label"], "cellb" if k == "net" else "cell"), P(T[k]["text"], "rb" if k == "net" else "r"), T[k]["previous_text"] or "taqqoslanmagan", (T[k]["change"] or {}).get("diff_text") or "—"]
                                                                                                    for k in ("revenue", "expenses", "operating", "payroll_expense", "losses", "net", "mtd_revenue", "mtd_expenses", "mtd_net", "exposure") if k in T], [46, 40, 40, 36], {1, 2, 3}))
            ms = f["months"]
            if any(Decimal(x["revenue"]) or Decimal(x["expenses"]) for x in ms):
                st.append(KeepTogether([P("Oylar bo‘yicha, million so‘m", "h3"), Bars([f"{x['month'][5:7]}.{x['month'][:4]}" for x in ms], [(T_("Daromad"), [float(x["revenue"]) for x in ms], REV), (T_("Xarajat"), [float(x["expenses"]) for x in ms], EXP)], 40 * mm, fmt_v=_mln)]))
            for kind, title in (("workshop", "Sexlar taqqoslashi, so‘m"), ("warehouse", "Omborlar taqqoslashi, so‘m")):
                us = [u for u in f["units"] if u["kind"] == kind]
                if us:
                    st.append(KeepTogether([P(title, "h3"), table(["Bo‘linma", "Daromad", "Xarajat", "Natija", "Oldingi natija"], [[u["name"], money(u["revenue"]), money(u["expenses"]), P(money(u["net"]), "rb", RED if Decimal(u["net"]) < 0 else None), money(u["previous_net"]) if f["comparable"] else "—"] for u in us], [40, 28, 28, 28, 28], {1, 2, 3, 4})]))
            if f["categories"]["expense"]:
                st.append(KeepTogether([P("Eng katta xarajatlar, so‘m", "h3"), table(["Turkum", "Summa"], [[c["label"], money(c["amount"])] for c in f["categories"]["expense"][:6]], [60, 30], {1})]))
        if p := v.get("payroll"):
            st.append(P("Ish haqi", "h3"))
            if p["periods"]:
                st.append(table(["Davr", "Holat", "Xodimlar", "Jami, so‘m"], [[x["name"], "Yakunlangan" if x["status"] == "finalized" else "Qoralama", sum(e["period"] == x["name"] for e in p["employees"]), P(dig(Decimal(x["total"])), "rb")] for x in p["periods"]], [50, 30, 20, 34], {2, 3}))
                st.append(P("Xodimlar kesimi Excel faylidagi “Ish haqi” varag‘ida.", "small"))
            else:
                st.append(P("Bu davrda tugagan ish haqi davri yo‘q."))
    # 5
    if v["kind"] != "critical" and set(G) - {"finance", "payroll"}:
        st += sec("O‘zgarishlar va taqqoslash")
        rows = [[m["label"], P(m["text"], "rb"), m["previous_text"], P(m["change"]["diff_text"], "r", GREEN if m["change"]["good"] else RED if m["change"]["good"] is False else None), pct(m["change"])] for m in v["metrics"] if m["change"] and m["group"] not in ("finance", "payroll") and (m["change"]["direction"] != "same" or m["kpi"])]
        st.append(table(["Ko‘rsatkich", v["period"]["label"], v["previous"]["label"], "Farq", "O‘zgarish"], rows, [54, 32, 36, 22, 20], {1, 2, 3, 4}) if rows else P("Oldingi davr uchun yetarli ma’lumot yo‘q, shuning uchun taqqoslash qilinmadi."))
        if v.get("units") and v["unit_columns"]:
            cols = v["unit_columns"]
            st.append(KeepTogether([P("Bo‘linmalar bo‘yicha", "h3"), table(["Bo‘linma", "Turi", *[c["label"] for c in cols]], [[u["name"], L.UNIT[u["kind"]], *[u["metrics"].get(c["key"], "—") for c in cols]] for u in v["units"]], [36, 14, *[18] * len(cols)], set(range(2, 2 + len(cols))))]))
        s = v["series"]
        if "present" in s and sum(s["present"]) and not s["hourly"]:
            st.append(KeepTogether([P("Davomat, kun bo‘yicha (kishi)", "h3"), Bars(s["x"], [(T_("Kelganlar"), s["present"], CYAN)], 28 * mm, every=max(1, len(s["x"]) // 10))]))
        if bad := [a for a in v.get("attendance", []) if a["late"] or a["absent"]]:
            st.append(KeepTogether([P("Kechikish yoki kelmagan kuni bor xodimlar", "h3"), table(["Xodim", "Lavozim", "Kelgan kun", "Kechikish", "Kelmagan"], [[a["name"], a["position"] or "—", a["days"], a["late"], a["absent"]] for a in sorted(bad, key=lambda a: (-a["absent"], -a["late"]))[:12]], [44, 34, 18, 18, 18], {2, 3, 4})]))
    # 6
    st += sec("Tahliliy kuzatuvlar")
    for o in v["observations"]:
        e = o["evidence"]
        ev = f"{e['label']}: {e['current']}" + (T_(", oldin {0}, farq {1}").replace("{0}", e["previous"]).replace("{1}", e["diff"]) + (f" ({e['pct']})" if e["pct"] else "") if e["previous"] is not None else "") + f". {T_('Davr')}: {e['period']}" + (f" / {e['previous_period']}" if e["previous_period"] else "") + (f". {T_('Manba')}: " + ", ".join(r["label"] for r in e["refs"]) if e["refs"] else "") + "."
        t = Table([["", [P(o["text"], "ob"), P(ev, "small")]]], colWidths=[3 * mm, CW - 3 * mm])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, 0), SEV[o["severity"]]), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 3), ("LEFTPADDING", (1, 0), (1, 0), 8)]))
        st += [KeepTogether([t]), Spacer(1, 2.2 * mm)]
    if not v["observations"]:
        st.append(P("E’tibor talab qiladigan o‘zgarish topilmadi."))
    # 7
    st += sec("Tavsiya etilgan amallar")
    st.append(P("Bular taklif, fakt emas. Qarorni inson chiqaradi, tizim o‘zi hech narsani o‘zgartirmaydi.", "small"))
    st.append(Spacer(1, 1.5 * mm))
    st += [Paragraph(f"• {escape(r['text'])} <font color='#5F6C82' size='7.6'>{T_('Sabab')}: {escape(r['because'][:1].lower() + r['because'][1:])}.</font>", S["p"]) for r in v["recommendations"]] or [P("Alohida amal talab qilinmaydi.")]
    # 8
    st += sec("Manba va cheklovlar")
    src = v["source"]
    st.append(P(f"{T_('Manba')}: " + ("; ".join(f"{k.lower()}: {n}" for k, n in src["counts"].items()) or T_("biriktirilgan bo‘linmalar yozuvlari")) + T_(f". Yig‘ilgan vaqt: {at(src['collected_at'], '%d.%m.%Y %H:%M:%S')} (Toshkent). Raqamlar {src['checks']} ta mustaqil hisob bilan solishtirilgan.")))
    st += [P(f"• {g}") for g in v["gaps"]]
    st += [Spacer(1, 1.5 * mm), P(f"{v['scope']['text']}. Nusxa izi: {src['digest'][:16]}. Saytdagi manzil: {url}/ai-hisobotlar/{v['id']}", "small")]

    head_h = 40 * mm

    def first(c, doc) -> None:
        c.setFillColor(NAVY)
        c.rect(0, A4[1] - head_h, W, head_h, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Sofia", 13)
        c.drawString(M, A4[1] - 13 * mm, "Aqillik HR")
        c.setFont("On", 8.4)
        c.setFillColor(C("#B8C4D8"))
        c.drawRightString(W - M, A4[1] - 13 * mm, f"{v['code']}   {at(v['generated_at'])}")
        c.setFillColor(colors.white)
        size = 24
        title = v["title"]
        while c.stringWidth(title, "Sofia", size) > CW and size > 13:
            size -= 1
        c.setFont("Sofia", size)
        c.drawString(M, A4[1] - 25.5 * mm, title)
        c.setFont("On", 10)
        c.setFillColor(C("#B8C4D8"))
        c.drawString(M, A4[1] - 33 * mm, v["org"] + (f", {', '.join(v['scope']['units'])}" if v["scope"]["units"] else ""))
        foot(c, doc)

    def foot(c, doc) -> None:
        c.setFont("On", 7.2)
        c.setFillColor(INK3)
        c.drawString(M, 9 * mm, f"{'DEMO.  ' if v['is_demo'] else ''}{v['org']}.  {v['title']}"[:110])
        c.drawRightString(W - M, 9 * mm, T_(f"{doc.page}-bet"))

    out = io.BytesIO()
    doc = BaseDocTemplate(out, pagesize=A4, title=f"{'DEMO ' if v['is_demo'] else ''}{v['title']}", author=v["org"], subject=v["scope"]["text"])
    pad = {"leftPadding": 0, "rightPadding": 0, "topPadding": 0, "bottomPadding": 0}
    doc.addPageTemplates([PageTemplate("birinchi", [Frame(M, 17 * mm, CW, A4[1] - head_h - 23 * mm, **pad)], onPage=first, autoNextPageTemplate="keyingi"), PageTemplate("keyingi", [Frame(M, 17 * mm, CW, A4[1] - 31 * mm, **pad)], onPage=foot)])
    doc.build(st)
    return out.getvalue()

"""Ko'rsatkichlar ro'yxati va yagona formatlash. Telegram, sayt, PDF va Excel shu yerdagi matnni ko'rsatadi."""
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

GROUPS = {"ops": "Kuzatuv va hodisalar", "docs": "Ombor hujjatlari", "workforce": "Xodimlar va davomat", "finance": "Moliya", "payroll": "Ish haqi"}
KINDS = {"daily": "Kunlik hisobot", "weekly": "Haftalik tahlil", "monthly": "Oylik hisobot", "critical": "Kritik hodisa", "financial": "Moliyaviy tahlil", "warehouse": "Ombor samaradorligi", "workforce": "Xodimlar hisoboti"}
KIND_GROUPS = {"daily": tuple(GROUPS), "weekly": tuple(GROUPS), "monthly": tuple(GROUPS), "critical": ("ops",), "financial": ("finance", "payroll"), "warehouse": ("ops", "docs"), "workforce": ("workforce",)}
MUST = {"critical": "ops", "financial": "finance", "warehouse": "ops"}     # shu guruhsiz hisobotning ma'nosi yo'q
RULES = {"zone": "Taqiqlangan zona buzildi", "critical": "Kritik hodisa", "camera": "Kamera bilan aloqa uzildi", "safety": "Xavfsizlik hodisalari takrorlandi", "discrepancy": "Hujjatdan katta farq"}
MONTHS = ("Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun", "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr")


@dataclass(frozen=True)
class Metric:
    label: str
    group: str
    unit: str = "count"     # count | money | hours | text
    better: str = ""        # up | down | "" (yaxshi-yomoni yo'q)
    state: bool = False     # davr oxiridagi holat, yig'indi emas
    kpi: bool = True


METRICS: dict[str, Metric] = {
    "incidents": Metric("Yangi hodisalar", "ops", better="down"), "critical": Metric("Kritik hodisalar", "ops", better="down"), "zone": Metric("Zona buzilishi", "ops", better="down"),
    "open": Metric("Hal qilinmagan hodisalar", "ops", better="down", state=True), "reviewed": Metric("Ko‘rib chiqilgan hodisalar", "ops", better="up"),
    "people": Metric("Aniqlangan odam", "ops"), "vehicles": Metric("Aniqlangan transport", "ops"), "safety": Metric("Xavfsizlik (demo simulyatsiya)", "ops", better="down"),
    "cameras_active": Metric("Ishlayotgan kameralar", "ops", better="up", state=True), "cameras_offline": Metric("Aloqasiz kameralar", "ops", better="down", state=True), "camera_failures": Metric("Kamera uzilishlari", "ops", better="down", kpi=False),
    "top_camera": Metric("Eng ko‘p hodisa bo‘lgan kamera", "ops", "text", kpi=False), "top_camera_count": Metric("Shu kameradagi hodisalar", "ops", kpi=False), "open_old": Metric("Bir kundan beri qarorsiz hodisalar", "ops", better="down", state=True, kpi=False),
    "same_week": Metric("Shu kamerada shunday hodisalar, yetti kun", "ops", better="down", kpi=False), "same_hour": Metric("Shu kameradagi xavfsizlik hodisalari, bir soat", "ops", better="down", kpi=False), "on_duty_now": Metric("Hodisa paytida ishda bo‘lganlar", "ops", kpi=False),
    "goods": Metric("Kuzatilgan tovar harakati", "docs"), "discrepancies": Metric("Hujjatdan farqlar", "docs", better="down"), "manual_review": Metric("Qo‘lda tekshiriladigan", "docs", better="down", kpi=False),
    "docs_in": Metric("Kirim hujjatlari", "docs"), "docs_out": Metric("Chiqim hujjatlari", "docs"),
    "present": Metric("Ishga kelganlar", "workforce", better="up"), "late": Metric("Kechikishlar", "workforce", better="down"), "absent": Metric("Kelmaganlar", "workforce", better="down"),
    "overtime": Metric("Qo‘shimcha ish", "workforce", "hours"), "no_checkout": Metric("Chiqishi qayd etilmagan", "workforce", better="down", kpi=False), "pending_att": Metric("Tasdiq kutayotgan davomat", "workforce", better="down", state=True),
    "revenue": Metric("Daromad", "finance", "money", "up"), "expenses": Metric("Xarajat", "finance", "money", "down"), "net": Metric("Moliyaviy natija", "finance", "money", "up"), "operating": Metric("Operatsion xarajat", "finance", "money", "down", kpi=False),
    "payroll_expense": Metric("Ish haqi xarajati", "finance", "money", kpi=False), "losses": Metric("Tasdiqlangan inventar zarari", "finance", "money", "down", kpi=False), "unallocated": Metric("Taqsimlanmagan xarajat", "finance", "money", "down", kpi=False),
    "mtd_revenue": Metric("Oy boshidan daromad", "finance", "money", "up", kpi=False), "mtd_expenses": Metric("Oy boshidan xarajat", "finance", "money", "down", kpi=False), "mtd_net": Metric("Oy boshidan natija", "finance", "money", "up"),
    "exposure": Metric("Ehtimoliy xavf (xarajat emas)", "finance", "money", "down", state=True, kpi=False), "pending_fin": Metric("Tasdiq kutayotgan moliyaviy yozuvlar", "finance", better="down", state=True, kpi=False),
    "best_unit": Metric("Eng yuqori natijali bo‘linma", "finance", "text", kpi=False), "best_unit_net": Metric("Eng yuqori bo‘linma natijasi", "finance", "money", kpi=False), "worst_unit": Metric("Eng past natijali bo‘linma", "finance", "text", kpi=False), "worst_unit_net": Metric("Eng past bo‘linma natijasi", "finance", "money", kpi=False),
    "top_expense": Metric("Eng katta xarajat turkumi", "finance", "text", kpi=False), "top_expense_amount": Metric("Shu turkum summasi", "finance", "money", kpi=False),
    "payroll_total": Metric("Hisoblangan ish haqi", "payroll", "money"), "payroll_people": Metric("Ish haqi hisoblangan xodimlar", "payroll"), "payroll_overtime": Metric("Qo‘shimcha ish uchun", "payroll", "money", kpi=False),
    "payroll_bonus": Metric("Bonuslar", "payroll", "money", kpi=False), "payroll_deduction": Metric("Ushlanmalar", "payroll", "money", kpi=False), "payroll_state": Metric("Davr holati", "payroll", "text", kpi=False),
}
ONE = Decimal(1)


def group_digits(v: Decimal) -> str:
    v = v.quantize(Decimal("0.01"), ROUND_HALF_UP)
    i, f = f"{abs(v):.2f}".split(".")
    s = f"{int(i):,}".replace(",", "\u00a0") + (f",{f}".rstrip("0") if int(f) else "")
    return ("−" if v < 0 else "") + s


def show(key: str, value) -> str:
    """Bitta ko'rsatkichning yagona matn ko'rinishi."""
    if value is None:
        return "ma’lumot yo‘q"
    unit = METRICS[key].unit
    if unit == "text":
        return str(value)
    s = group_digits(Decimal(str(value)))
    return f"{s}\u00a0so‘m" if unit == "money" else f"{s}\u00a0soat" if unit == "hours" else s


def change(key: str, m: dict) -> dict | None:
    """Oldingi davr bilan farq. Taqqoslab bo'lmasa None: yo'q tendensiya haqida gapirilmaydi."""
    if not m.get("comparable") or m.get("previous") is None or m.get("value") is None or METRICS[key].unit == "text":
        return None
    a, b = Decimal(str(m["value"])), Decimal(str(m["previous"]))
    d = a - b
    pct = None if b == 0 else (d / abs(b) * 100).quantize(Decimal("0.1"), ROUND_HALF_UP)
    return {"diff": str(d), "diff_text": ("+" if d > 0 else "") + show(key, d), "abs_text": show(key, abs(d)), "pct": None if pct is None else str(pct), "pct_text": None if pct is None else group_digits(abs(pct)) + "%",
            "direction": "up" if d > 0 else "down" if d < 0 else "same", "good": None if d == 0 or not METRICS[key].better else (d > 0) == (METRICS[key].better == "up")}


assert all(k.replace("_", "").isalpha() for k in METRICS), "kalitda raqam bo'lsa matndagi {belgi} o'qilmaydi"

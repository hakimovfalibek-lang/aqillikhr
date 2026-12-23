"""Izoh: raqamlardan matn. Matnda raqam o'rniga {kalit} turadi, qiymatni doim server qo'yadi.

Ikki yozuvchi bor: qoidalar (har doim ishlaydi) va AI modeli (ixtiyoriy, ai.py). Ikkalasi bir xil shaklda qaytaradi va bir xil tekshiruvdan o'tadi.
Har ruxsat guruhi alohida yoziladi: moliya matni moliyani ko'rmaydigan odamga hech qanday yo'l bilan tushib qolmaydi.
"""
import re
from decimal import Decimal

from .schema import GROUPS, METRICS, change, show

TOKEN = re.compile(r"\{([a-z_]+)(?:\.(prev|diff|pct))?\}")
WORD = {"daily": ("Kun davomida", "oldingi kunning shu vaqtiga"), "weekly": ("Hafta davomida", "oldingi haftaga"), "monthly": ("Oy davomida", "oldingi oyga")}
LINKS = {"zone": "/hodisalar?scope=all&category=zone_breach", "critical": "/hodisalar?severity=critical", "incidents": "/hodisalar", "open": "/hodisalar?status=new&status=under_review", "open_old": "/hodisalar?status=new&status=under_review", "vehicles": "/hodisalar?scope=all&category=vehicle_detected",
         "people": "/hodisalar?scope=all&category=person_appeared", "safety": "/hodisalar?scope=all&category=ppe_violation", "cameras_offline": "/kameralar", "cameras_active": "/kameralar", "camera_failures": "/hodisalar?scope=all&category=camera_error", "top_camera_count": "/hodisalar", "discrepancies": "/solishtirish", "goods": "/solishtirish",
         "manual_review": "/solishtirish?status=manual_review", "docs_in": "/hujjatlar?doc_type=incoming", "docs_out": "/hujjatlar?doc_type=outgoing", "late": "/davomat?tab=tarix&late=true", "absent": "/davomat?tab=tarix", "present": "/davomat?tab=tarix", "pending_att": "/davomat?tab=tarix&verification=pending", "no_checkout": "/davomat?tab=tarix", "overtime": "/davomat?tab=tarix",
         "payroll_total": "/ish-haqi", "payroll_state": "/ish-haqi", "exposure": "/moliya#xavf", "pending_fin": "/moliya/xarajat?status=pending", "worst_unit_net": "/moliya/bolinmalar", "best_unit_net": "/moliya/bolinmalar"}
CATEGORY = {"zone": ("zone_breach",), "vehicles": ("vehicle_detected",), "people": ("person_appeared",), "safety": ("ppe_violation", "fall_detected"), "camera_failures": ("camera_error",)}
SPAN = {"same_week": ("Hodisagacha yetti kun", "undan oldingi yetti kun"), "same_hour": ("Hodisagacha bir soat", ""), "on_duty_now": ("Hodisa lahzasi", "")}    # hisobot davridan boshqa oraliqda sanaladigan ko'rsatkichlar
SMALL = Decimal(5)     # bundan kichik asosdan foiz chiqarilmaydi: 1 → 2 "100% o'sish" emas


class Bad(ValueError):
    """Matn tekshiruvdan o'tmadi."""


def words(kind: str) -> tuple[str, str]:
    return WORD.get(kind, ("Shu davrda", "oldingi davrga"))


def render(text: str, M: dict) -> str:
    """{zone} → 7, {zone.prev} → 4, {zone.diff} → 3 (farq kattaligi), {zone.pct} → 75%."""
    def one(g: re.Match) -> str:
        k, f = g[1], g[2]
        if k not in M:
            raise Bad(f"noma'lum ko'rsatkich: {k}")
        if f is None:
            return show(k, M[k]["value"])
        c = change(k, M[k])
        if c is None:
            raise Bad(f"taqqoslab bo'lmaydigan ko'rsatkich: {k}")
        v = {"prev": show(k, M[k]["previous"]), "diff": c["abs_text"], "pct": c["pct_text"]}[f]
        if v is None:
            raise Bad(f"foiz mavjud emas: {k}")
        return v
    return TOKEN.sub(one, text)


def keys(text: str) -> list[str]:
    return list(dict.fromkeys(g[0] for g in TOKEN.findall(text)))


def refs(metric: str, data: dict, units: set | None) -> list[dict]:
    """Kuzatuv tayangan manba yozuvlari."""
    pick = lambda rows: [r for r in rows if units is None or units.intersection(r["units"])]  # noqa: E731
    ev = pick(data.get("events", []))
    if metric in ("open", "open_old"):
        rows = pick(data.get("open_refs", []))
    elif metric in CATEGORY:
        rows = [e for e in ev if e["category"] in CATEGORY[metric]]
    elif metric == "critical":
        rows = [e for e in ev if e["incident"] and e["severity"] == "critical"]
    elif metric in ("discrepancies", "goods", "manual_review"):
        want = {"discrepancies": ("mismatch", "no_document"), "manual_review": ("manual_review",)}.get(metric)
        rows = [e for e in ev if e["category"] == "goods_movement" and (want is None or e["recon"] in want)]
    elif metric in ("incidents", "reviewed"):
        rows = [e for e in ev if e["incident"]]
    elif metric == "exposure":
        return [{"type": "event", "id": x["event_id"], "label": f"№{x['event']}"} for x in data.get("finance", {}).get("exposures", [])[:6]]
    else:
        rows = []
    return [{"type": "event", "id": e["id"], "label": f"№{e['number']}"} for e in rows[:6]]


def evidence(metric: str, M: dict, data: dict, units: set | None) -> dict:
    """Dalilni doim server biriktiradi, AI emas."""
    x, c = M[metric], change(metric, M[metric])
    return {"metric": metric, "label": METRICS[metric].label, "current": show(metric, x["value"]), "previous": show(metric, x["previous"]) if c else None, "diff": c["diff_text"] if c else None, "pct": c["pct_text"] if c and Decimal(str(x["previous"])) >= SMALL else None,
            "direction": c["direction"] if c else None, "period": SPAN.get(metric, (data["period"]["label"], ""))[0], "previous_period": SPAN.get(metric, ("", data["previous"]["label"]))[1] if c else None, "refs": refs(metric, data, units), "link": LINKS.get(metric)}


# ---------- qoidalar ----------
def _trend(k: str, M: dict, floor: int, share: int) -> dict | None:
    c = change(k, M[k]) if k in M else None
    if not c or c["direction"] == "same" or abs(Decimal(c["diff"])) < floor or (c["pct"] is not None and abs(Decimal(c["pct"])) < share):
        return None
    return c


def _change_text(k: str, c: dict, M: dict) -> str:
    """Zona buzilishi 4 tadan 7 taga ko'paydi (75%). / Daromad 139 000 000 so'mdan 46 600 000 so'mga pasaydi (66,5%)."""
    up, ta = c["direction"] == "up", " ta" if METRICS[k].unit == "count" else ""
    verb = ("ko‘paydi" if up else "kamaydi") if ta else ("oshdi" if up else "pasaydi")
    pct = f" ({{{k}.pct}})" if c["pct"] is not None and Decimal(str(M[k]["previous"])) >= SMALL else ""
    return f"{METRICS[k].label} {{{k}.prev}}{ta}dan {{{k}}}{ta}ga {verb}{pct}."


def rules(group: str, kind: str, M: dict, data: dict) -> dict:
    """Qoida asosidagi tahlil: faqat hisoblangan farq va holatlardan."""
    w, than = words(kind)
    v = lambda k: Decimal(str(M[k]["value"])) if k in M and M[k]["value"] is not None and METRICS[k].unit != "text" else Decimal(0)  # noqa: E731
    S: list[str] = []
    O: list[tuple[str, str, str]] = []       # (ko'rsatkich, jiddiylik, matn)
    R: list[tuple[str, str]] = []            # (sabab ko'rsatkichi, tavsiya)
    def tr(k: str, floor: int = 2, share: int = 25, sev: str = "info") -> dict | None:
        c = _trend(k, M, floor, share)
        if c:
            O.append((k, sev if c["good"] is False else "info", _change_text(k, c, M)))
        return c

    if group == "ops":
        if kind == "critical" and data.get("event"):
            return _critical(M, data)
        if not v("incidents"):
            S.append(f"{w} tekshiruv talab qiladigan hodisa qayd etilmadi.")
        else:
            S.append(f"{w} {{incidents}} ta yangi hodisa qayd etildi" + (", {critical} tasi kritik." if v("critical") else ", kritigi yo‘q."))
        c = change("incidents", M["incidents"])
        if c and c["direction"] != "same":
            S.append(f"Bu {than} nisbatan {{incidents.diff}} taga {'ko‘p' if c['direction'] == 'up' else 'kam'}.")
        if v("open"):
            S.append("{open} ta hodisa menejer qarorini kutmoqda.")
        if c := tr("zone", 1, 20, "warning"):
            if c["good"] is False:
                R.append(("zone", "Zona chegarasi, belgilar va kirish tartibini joyida ko‘rib chiqing."))
        tr("critical", 1, 20, "critical")
        tr("incidents", 3, 25, "warning")
        tr("vehicles", 3, 40)
        tr("people", 5, 40)
        if v("top_camera_count") >= 3 and v("top_camera_count") * 100 >= v("incidents") * 40:
            O.append(("top_camera_count", "warning", "Hodisalarning eng ko‘pi “{top_camera}” kamerasida: {top_camera_count} ta."))
            R.append(("top_camera_count", "“{top_camera}” kamerasi ko‘rayotgan joyda takrorlanishning sababini tekshiring."))
        if v("open_old"):
            O.append(("open_old", "warning", "{open_old} ta hodisa bir kundan beri qarorsiz turibdi."))
            R.append(("open_old", "Eski hodisalarga mas’ul belgilang va qaror chiqaring."))
        elif v("open"):
            R.append(("open", "Ochiq hodisalarni ko‘rib chiqing."))
        if v("cameras_offline"):
            O.append(("cameras_offline", "critical", "{cameras_offline} ta kamera bilan aloqa yo‘q. U yerda kuzatuv olib borilmayapti."))
            R.append(("cameras_offline", "Kamera, kabel va kompyuterni tekshiring."))
        if v("camera_failures"):
            O.append(("camera_failures", "warning", "Davr ichida kamera uzilishi {camera_failures} marta qayd etilgan."))
        if v("safety"):
            O.append(("safety", "info", "Himoya vositasi va yiqilish bo‘yicha {safety} ta DEMO hodisa bor. Bular simulyatsiya, model natijasi emas."))
    elif group == "docs":
        S.append("Kuzatilgan {goods} ta tovar harakatidan {discrepancies} tasi hujjatga mos kelmadi." if v("discrepancies") else "Kuzatilgan {goods} ta tovar harakatida hujjatdan farq topilmadi." if v("goods") else f"{w} skaner yoki tarozidan tovar harakati qayd etilmadi.")
        S.append("{docs_in} ta kirim va {docs_out} ta chiqim hujjati o‘tkazilgan." if v("docs_in") and v("docs_out") else "{docs_in} ta kirim hujjati o‘tkazilgan." if v("docs_in") else "{docs_out} ta chiqim hujjati o‘tkazilgan." if v("docs_out") else "Kirim yoki chiqim hujjati o‘tkazilmagan.")
        if v("discrepancies"):
            if not tr("discrepancies", 2, 25, "warning"):
                O.append(("discrepancies", "warning", "{discrepancies} ta harakatda miqdor hujjatdan farq qildi yoki hujjat topilmadi. Bu aybning isboti emas."))
            R.append(("discrepancies", "Farqli harakatlarni hujjat va video bilan solishtiring, kerak bo‘lsa sanab chiqing."))
        if v("manual_review"):
            R.append(("manual_review", "Avtomatik solishtirilmagan {manual_review} ta harakatni qo‘lda tekshiring."))
    elif group == "workforce":
        one = data["period"]["label"].find("–") < 0 and kind in ("daily", "critical")
        S.append("Davomat yozuvi yo‘q." if not v("present") and not v("absent") else ("Ishga {present} kishi keldi" if one else "Davomat {present} kishi-kun") + (", {late} tasi kechikish bilan" if v("late") else ", kechikish yo‘q") + (", {absent} ta kelmagan holat bor." if v("absent") else "."))
        tr("late", 2, 25, "warning")
        tr("absent", 2, 25, "warning")
        tr("present", 5, 10)
        tr("overtime", 4, 30)
        if v("no_checkout"):
            O.append(("no_checkout", "warning", "{no_checkout} ta yozuvda chiqish vaqti yo‘q."))
            R.append(("no_checkout", "Chiqishi qayd etilmagan yozuvlarni tuzating, aks holda ish haqi davri yakunlanmaydi."))
        if v("pending_att"):
            R.append(("pending_att", "{pending_att} ta davomat yozuvini tasdiqlang yoki rad eting."))
        if c := change("late", M["late"]):
            if c["good"] is False and abs(Decimal(c["diff"])) >= 2:
                R.append(("late", "Kechikish ko‘p uchragan smena bilan sababini gaplashib ko‘ring."))
    elif group == "finance":
        if v("revenue") and v("expenses"):
            S.append(f"{w} {{revenue}} daromad va {{expenses}} xarajat tasdiqlandi, natija {{net}}.")
        elif v("revenue") or v("expenses"):
            S.append(f"{w} {{revenue}} daromad tasdiqlandi, xarajat yozuvi yo‘q." if v("revenue") else f"{w} {{expenses}} xarajat tasdiqlandi, daromad yozuvi yo‘q.")
        else:
            S.append(f"{w} tasdiqlangan daromad yoki xarajat yozuvi yo‘q.")
        if "mtd_net" in M:
            S.append("Oy boshidan natija {mtd_net}.")
        big = 1_000_000
        for k in ("mtd_revenue", "mtd_expenses", "mtd_net") if kind == "daily" else ("revenue", "expenses", "net"):   # bir kunlik pul oqimi tabiatan notekis, oy boshidan solishtiriladi
            tr(k, big, 10, "warning")
        if "worst_unit_net" in M and v("worst_unit_net") < 0:
            O.append(("worst_unit_net", "warning", "“{worst_unit}” bo‘linmasi davrni zarar bilan yakunladi: {worst_unit_net}."))
            R.append(("worst_unit_net", "“{worst_unit}” xarajatlarini turkumlar bo‘yicha ko‘rib chiqing."))
        if "best_unit_net" in M and v("best_unit_net") > 0:
            O.append(("best_unit_net", "info", "Eng yuqori natija “{best_unit}” bo‘linmasida: {best_unit_net}."))
        if "top_expense_amount" in M:
            O.append(("top_expense_amount", "info", "Eng katta xarajat turkumi {top_expense}: {top_expense_amount}."))
        if v("exposure"):
            O.append(("exposure", "warning", "Hal qilinmagan hodisalar bo‘yicha ehtimoliy xavf {exposure}. Bu baho, xarajatga kirmagan."))
        if v("pending_fin"):
            R.append(("pending_fin", "Tasdiq kutayotgan {pending_fin} ta moliyaviy yozuvni ko‘rib chiqing."))
    elif group == "payroll":
        if "payroll_total" in M:
            S.append("{payroll_people} xodimga {payroll_total} ish haqi hisoblangan, davr holati: {payroll_state}.")
            tr("payroll_total", 500_000, 5)
            if M["payroll_state"]["value"] != "yakunlangan":
                R.append(("payroll_state", "Ish haqi hisobini tekshirib, davrni yakunlang."))
    return {"engine": "rules", "summary": [{"t": t, "m": keys(t)} for t in S], "observations": [{"metric": k, "severity": s, "t": t} for k, s, t in O], "recommendations": [{"t": t, "because": k} for k, t in R]}


def _critical(M: dict, data: dict) -> dict:
    """Kritik hodisa hisoboti: nima bo'ldi, qayerda, avval ham bo'lganmi, nima qilish kerak."""
    e = data["event"]
    place = ", ".join(x for x in (e["place"], e["camera"]) if x)
    S = [f"{e['title']}. {place}, {data['period']['label']}."]
    if e.get("on_duty") is not None:
        S.append("O‘sha paytda omborda ishda bo‘lganlar: {on_duty_now} kishi." if e["on_duty"] else "O‘sha paytda omborda hech kim ishda qayd etilmagan.")
    if e.get("recon_summary"):
        S.append(e["recon_summary"])
    O = [("same_hour", "critical", "Shu kamerada bir soat ichida {same_hour} ta xavfsizlik hodisasi bo‘ldi.")] if data.get("rule") == "safety" else []
    O += [("same_week", "warning", "Shu kamerada xuddi shunday hodisa oxirgi yetti kunda {same_week} marta qayd etilgan." if e["same_week"] else "Shu kamerada xuddi shunday hodisa oxirgi yetti kunda qayd etilmagan.")]
    R = {"zone_breach": "Videoni ko‘ring va joyga odam yuboring.", "camera_error": "Kamera, kabel va kompyuterni tekshiring.", "goods_movement": "Hujjat va videoni solishtiring, tovarni sanab chiqing.", "fall_detected": "Odamning holatini darhol tekshiring.", "ppe_violation": "Himoya vositalarini joyida tekshiring."}
    return {"engine": "rules", "summary": [{"t": t, "m": keys(t)} for t in S], "observations": [{"metric": k, "severity": s, "t": t} for k, s, t in O], "recommendations": [{"t": R.get(e["category"], "Videoni ko‘ring va qaror chiqaring."), "because": "critical", "why": "Kritik signal"}, {"t": "Hodisa kartasida qaror chiqaring. Signal aybning isboti emas.", "because": "critical", "why": "Qarorni inson chiqaradi"}]}


# ---------- tekshiruv ----------
UP, DOWN = re.compile(r"oshdi|oshgan|ko‘pay|o‘sdi|o‘sgan|yuqorila|ortdi|ortgan", re.I), re.compile(r"kamay|pasay|qisqar|tushib ket|tushgan", re.I)
FORBID = [(re.compile(p, re.I), why) for p, why in (
    (r"o‘g‘ir|o‘g‘ri\b|talon|jinoyat|qasddan", "o'g'irlik haqida xulosa"), (r"aybdor|ayblan|ayblay|aybi bor", "ayblov"), (r"aniqlik|aniqligi|accuracy", "aniqlik foizi haqida da'vo"), (r"ishdan bo‘shat|ishdan haydash|jarima|maoshini|maoshidan", "xodimga nisbatan qaror"),
    (r"soliq|sof foyda|audit", "hisobda yo'q tushuncha"), (r"https?://|www\.|@", "havola"))]
# Rus va ingliz tilida ham xuddi shu taqiqlar: til almashgani bilan AI matniga qo'yilgan talab bo'shashmaydi
RULESET = {
    "uz": {"up": UP, "down": DOWN, "forbid": FORBID, "guess": re.compile(r"ehtimoliy|baho|hisobga kirma", re.I)},
    "ru": {"up": re.compile(r"вырос|увелич|возрос|повыс|прирост|рост(?!ом)\b", re.I), "down": re.compile(r"сниз|сниж|уменьш|упал|сократ|сокращ|падени[ея] (числ|дох|расх|результ)", re.I), "guess": re.compile(r"возможн|оценк|не входит в расх", re.I),
           "number": re.compile(r"\b(дв[ауе]\w*|тр(и|ёх|ех)|четыр\w*|пят(ь|и)|шест(ь|и)|сем(ь|и)|восем\w*|девят\w*|десят\w*|сорок\w*|сто|сот\w*|тысяч\w*|миллион\w*|миллиард\w*|половин\w*|вдвое|втрое|процент\w*)\b", re.I),
           "forbid": [(re.compile(p, re.I), why) for p, why in ((r"краж|украл|украд|воров|вор\b|хищен|преступ|умышлен", "o'g'irlik haqida xulosa"), (r"виновн|виноват|обвин", "ayblov"), (r"точност", "aniqlik foizi haqida da'vo"), (r"увол|штраф|наказ|лишить", "xodimga nisbatan qaror"), (r"налог|чист\w+ прибыл|аудит", "hisobda yo'q tushuncha"), (r"https?://|www\.|@", "havola"))]},
    "en": {"up": re.compile(r"\b(rose|risen|rising|increas\w*|grew|grown|climbed|went up)\b", re.I), "down": re.compile(r"\b(fell|fallen|falling|decreas\w*|declin\w*|dropped|shrank|went down)\b", re.I), "guess": re.compile(r"possible|potential|estimate", re.I),
           "number": re.compile(r"\b(two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|forty|fifty|hundreds?|thousands?|millions?|billions?|half|halved|doubled?|twice|tripled?|dozens?|percent)\b", re.I),
           "forbid": [(re.compile(p, re.I), why) for p, why in ((r"theft|steal|stole|thie(f|ves)|crim(e|inal)|deliberate", "o'g'irlik haqida xulosa"), (r"guilt|blame|culprit|accus", "ayblov"), (r"accura", "aniqlik foizi haqida da'vo"), (r"dismiss|sack\b|penal|\bfined?\b|cut (their|his|her) pay", "xodimga nisbatan qaror"), (r"\btax|net profit|audit", "hisobda yo'q tushuncha"), (r"https?://|www\.|@", "havola"))]},
}
NUMWORD = re.compile(r"\b(ikki|uch|to‘rt|besh|olti|yetti|sakkiz|to‘qqiz|o‘n|yigirma|o‘ttiz|qirq|ellik|oltmish|yetmish|sakson|to‘qson|yuz|ming|million|milliard|yarmi|baravar|barobar|o‘nlab|yuzlab|foiz)(ta|tasi|taga|tadan|inchi|nchi|ga|dan)?\b", re.I)
APOS = str.maketrans({"'": "‘", "`": "‘", "ʻ": "‘", "’": "‘", "ʼ": "‘"})


def check(text: str, M: dict, lang: str = "uz") -> str:
    """AI yozgan bitta jumla. Raqam faqat {kalit} orqali; yo'nalish so'zi haqiqiy farqqa mos; taqiqlangan da'vo yo'q. Tayyor matnni qaytaradi."""
    t = re.sub(r"\s+", " ", text).strip()
    if not 8 <= len(t) <= 420:
        raise Bad("uzunligi mos emas")
    bare = TOKEN.sub(" ", t).translate(APOS)
    if "{" in bare or "}" in bare:
        raise Bad("belgi noto'g'ri yozilgan")
    if re.search(r"\d", bare):
        raise Bad("raqam to'g'ridan-to'g'ri yozilgan")
    R = RULESET[lang]
    if g := R.get("number", NUMWORD).search(bare):
        raise Bad(f"son so'z bilan yozilgan: {g[0]}")
    for rx, why in R["forbid"]:
        if rx.search(bare):
            raise Bad(why)
    ks = keys(t)
    out = render(t, M)
    ch = {k: (change(k, M[k]) or {}).get("direction") for k in ks}
    if R["up"].search(bare) and "up" not in ch.values() or R["down"].search(bare) and "down" not in ch.values():
        raise Bad("o'zgarish yo'nalishi ma'lumotga mos emas")
    if "exposure" in ks and not R["guess"].search(bare):
        raise Bad("ehtimoliy xavf xarajat kabi yozilgan")
    return out


def finish(raw: dict, group: str, M: dict, data: dict, units: set | None) -> dict:
    """Shablon → tayyor matn va dalil. Natija nusxaga shu holda yoziladi."""
    obs = []
    for o in raw["observations"]:
        t = render(o["t"], M)
        if t not in [x["text"] for x in obs]:
            obs.append({"metric": o["metric"], "severity": o["severity"], "text": t, "evidence": evidence(o["metric"], M, data, units)})
    rank = {"critical": 0, "warning": 1, "info": 2}
    return {"group": group, "title": GROUPS[group], "engine": raw["engine"], "model": raw.get("model"), "note": raw.get("note"), "summary": [{"text": render(s["t"], M), "metrics": s["m"]} for s in raw["summary"]],
            "observations": sorted(obs, key=lambda o: rank[o["severity"]])[:4], "recommendations": [{"text": render(r["t"], M), "because": r.get("why") or METRICS[r["because"]].label, "link": None if r.get("why") else LINKS.get(r["because"])} for r in raw["recommendations"]][:3]}


def build(kind: str, data: dict, scopes_for_ai: set[str], use_ai: bool, langs: tuple[str, ...] = ("uz",)) -> dict:
    """Hamma doira va guruhlar uchun izoh. AI faqat kimdir ko'radigan doiralar uchun chaqiriladi, qolganlari qoida bilan.

    Qoida matnini lug'at uch tilga o'giradi. AI matni esa oluvchilar tillarining har birida alohida yoziladi; biror tilda chiqmasa, o'sha tilda qoida matni turadi."""
    from concurrent.futures import ThreadPoolExecutor

    from . import ai
    jobs = []
    for sk, sc in data["scopes"].items():
        us = None if sk == "all" else set(sk.split("+"))
        for g in data["groups"]:
            if us is not None and g in ("finance", "payroll"):
                continue
            if any(METRICS[k].group == g for k in sc["metrics"]):
                jobs.append((sk, g, us, sc["metrics"]))

    def extra(g: str, M: dict, us: set | None) -> dict:
        out = {}
        for x in langs:
            if x != "uz":
                try:
                    out[x] = finish(ai.write(g, kind, M, data, x), g, M, data, us)
                except (ai.Unavailable, Bad) as e:
                    out[x] = finish({**rules(g, kind, M, data), "note": str(e) or None}, g, M, data, us) | {"rules": True}
        return {"langs": out} if out else {}

    def one(j) -> tuple[str, dict]:
        sk, g, us, M = j
        raw, note = None, None
        if use_ai and sk in scopes_for_ai:
            try:
                raw = ai.write(g, kind, M, data)
                return sk, {**finish(raw, g, M, data, us), **extra(g, M, us)}
            except ai.Unavailable as e:
                note = str(e)
            except Bad as e:
                note = f"AI matni tekshiruvdan o‘tmadi ({e})"
        return sk, finish({**rules(g, kind, M, data), "note": note}, g, M, data, us)
    if use_ai:
        with ThreadPoolExecutor(4) as ex:
            res = list(ex.map(one, jobs))
    else:
        res = [one(j) for j in jobs]
    out: dict[str, list] = {}
    for sk, r in res:
        out.setdefault(sk, []).append(r)
    return out

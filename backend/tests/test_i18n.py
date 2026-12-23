"""Uch til: xatolar, hisobot, PDF, Excel, Telegram va lug'atlarning to'liqligi."""
import io
import itertools
import json
import re
from decimal import Decimal
from pathlib import Path

import pytest
from conftest import World, at, send
from openpyxl import load_workbook
from pypdf import PdfReader
from sqlalchemy import select

from app import i18n
from app import models as m
from app.i18n import _ as T
from app.services import notifications as nt
from app.services.reports import ai, narrate
from app.services.reports.schema import GROUPS, KINDS, METRICS, RULES
from app.services.reports.view import FULL, telegram, view

ROOT = Path(__file__).resolve().parents[2]
UZ = re.compile(r"[a-z][‘’][a-z]|[oOgG]‘|\b(ta|uchun|bilan|yo‘q|kerak|hodisa|xodim|qayd|davr|oldin)\b")     # o'zbekcha matn belgisi
CYR = re.compile("[а-яё]", re.I)
pdf_text = lambda b: re.sub(r"\s+", " ", " ".join(p.extract_text() for p in PdfReader(io.BytesIO(b)).pages).replace("\u00a0", " "))  # noqa: E731
holes = lambda s: sorted(set(re.findall(r"\{(\d+)", s)))  # noqa: E731


def test_backend_books_are_complete_and_keep_every_value():
    ru, en = (json.loads((ROOT / "backend/app/locales" / f"{x}.json").read_text("utf-8")) for x in ("ru", "en"))
    assert set(ru) == set(en) and len(ru) > 900
    for k in ru:
        for v in (ru[k], en[k]):
            assert v and (holes(v) == holes(k) or "AI matni" in k), k
        assert not CYR.search(en[k]), k
    for x in [*GROUPS.values(), *KINDS.values(), *RULES.values(), *(v.label for v in METRICS.values()), *nt.STATUS_LABEL.values(), *nt.RECON_LABEL.values(), *nt.SEV_HEAD.values(), *nt.RISK.values()]:
        assert CYR.search(T(x, "ru")) and T(x, "en") != x, x


def test_frontend_books_match_the_code():
    d = {x: json.loads((ROOT / f"frontend/src/locales/{x}.json").read_text("utf-8")) for x in i18n.LANGS}
    assert set(d["uz"]) == set(d["ru"]) == set(d["en"])
    for k, v in d["uz"].items():
        assert holes(v) == holes(d["ru"][k]) == holes(d["en"][k]), k
        assert not CYR.search(d["en"][k]), k
    src = "\n".join(p.read_text("utf-8") for p in (ROOT / "frontend/src").rglob("*.ts*"))
    used = set(re.findall(r'\b(?:tx|rich)\("([^"]+)"', src))
    assert used <= set(d["uz"]), used - set(d["uz"])
    assert not set(d["uz"]) - used, f"ishlatilmagan kalitlar: {sorted(set(d['uz']) - used)[:20]}"


def test_accept_language_and_personal_choice(a, anon):
    assert [i18n.pick(x) for x in ("ru-RU,ru;q=0.9,en;q=0.8", "de,en;q=0.3,uz;q=0.7", "fr", "", None, "en;q=x,ru")] == ["ru", "uz", None, None, None, "ru"]
    say = lambda h: anon.get("/api/v1/auth/me", headers=h).json()["error"]["message"]  # noqa: E731
    assert say({}) == "Tizimga kiring." and say({"Accept-Language": "ru"}) == "Войдите в систему." and say({"Accept-Language": "en-GB"}) == "Please sign in."
    c = a.client("owner")
    assert {k: c.get("/api/v1/auth/me").json()["user"][k] for k in ("language", "language_chosen")} == {"language": "uz", "language_chosen": False}
    r = c.put("/api/v1/auth/preferences", json={"language": "ru"})
    assert r.json()["user"]["language"] == "ru" and r.json()["role_label"] == "Владелец"
    # Hisobdagi tanlov brauzer sarlavhasidan ustun, ?lang= esa ikkalasidan
    assert c.get("/api/v1/auth/me", headers={"Accept-Language": "en"}).json()["role_label"] == "Владелец"
    assert c.get("/api/v1/auth/me?lang=en").json()["role_label"] == "Owner"
    assert c.put("/api/v1/auth/preferences", json={"language": "de"}).status_code == 422
    assert a.client("manager").get("/api/v1/auth/me").json()["role_label"] == "Menejer"       # boshqa odamning tili o'zgarmadi
    log = a.db.scalars(select(m.AuditLog).where(m.AuditLog.action == "auth.language")).one()
    assert log.summary == "Tilni o‘zgartirdi: Русский" and log.changes["language"] == {"eski": None, "yangi": "ru"}


def test_what_people_typed_is_never_translated(a):
    """Tizim matni tarjima qilinadi, foydalanuvchi yozgani esa so'zma-so'z qoladi."""
    c = a.client("owner")
    a.cam.name = "Ombor"                       # lug'atda bor so'z, lekin kamera nomi
    a.emp.full_name = "Kamera Xodimov"
    a.db.commit()
    x = c.get("/api/v1/cameras?lang=en").json()
    assert "Ombor" in json.dumps(x, ensure_ascii=False)
    assert c.get("/api/v1/employees?lang=ru").json()[0]["full_name"] == "Kamera Xodimov"
    e = send(c, a.key("ingest"), vaqt=at(23, 30).isoformat(), matn="Maxsus eslatma").json()["id"]
    d = c.get(f"/api/v1/events/{e}?lang=ru").json()
    assert d["description"] == "Maxsus eslatma" and CYR.search(d["rule_hits"][0]["text"])


def test_every_rule_sentence_has_ru_and_en(a):
    """Qoida dvigateli yozishi mumkin bo'lgan har bir jumla: hamma tarmoqlar aylanib chiqiladi."""
    seen = set()
    text = {"top_camera": "Yo‘lak", "best_unit": "A", "worst_unit": "B", "top_expense": "xomashyo", "payroll_state": "qoralama, hali yakunlanmagan"}
    for kind, lvl, prev in itertools.product(("daily", "weekly", "monthly", "warehouse"), (0, 1, 7, 9_000_000), (0, 5, 20, 30_000_000)):
        M = {k: {"value": text.get(k, str(lvl) if v.unit != "money" else str(Decimal(lvl) * (-1 if k == "worst_unit_net" else 1))), "previous": text.get(k, str(prev)), "comparable": True} for k, v in METRICS.items()}
        for off in ((), ("late",), ("absent", "critical"), ("late", "absent"), ("docs_in", "discrepancies"), ("docs_out", "goods"), ("docs_in", "docs_out"), ("expenses",), ("revenue",), ("incidents",), ("present", "absent")):
            Z = {**M, **{k: {**M[k], "value": "0"} for k in off}}
            data = {"period": {"label": "21.12.2026" if kind == "daily" else "01.12.2026 – 07.12.2026"}}
            for g in GROUPS:
                r = narrate.rules(g, kind, Z, data)
                seen |= {narrate.render(x["t"], Z) for p in ("summary", "observations", "recommendations") for x in r[p]}
    for has, week, rule, cat in itertools.product((None, 0, 2), (0, 3), ("safety", "zone"), ("zone_breach", "camera_error", "goods_movement", "fall_detected", "ppe_violation", "other")):
        M = {"on_duty_now": {"value": str(has or 0)}, "same_week": {"value": str(week)}, "same_hour": {"value": "4"}}
        r = narrate._critical(M, {"rule": rule, "period": {"label": "22.12.2026 14:30"}, "event": {"title": "Kritik hodisa", "place": None, "camera": "K", "on_duty": has, "same_week": week, "category": cat}})
        seen |= {narrate.render(x["t"], M) for p in ("summary", "observations", "recommendations") for x in r[p][(1 if p == "summary" else 0):]}
    assert len(seen) > 250
    for s in seen:
        ru, en = T(s, "ru"), T(s, "en")
        assert CYR.search(ru) and not UZ.search(ru.replace("Yo‘lak", "")), (s, ru)
        assert en != s and not CYR.search(en) and not UZ.search(en.replace("Yo‘lak", "")), (s, en)
        num = lambda t: sorted(re.findall(r"\d+", re.sub(r"(?<=\d)[\u00a0,](?=\d{3})", "", t)))  # noqa: E731
        assert set(num(s)) == set(num(en)) == set(num(ru)), (s, ru, en)     # tarjimada birorta raqam yo'qolmaydi


def test_ambiguous_sentence_is_split_at_the_number():
    s = "Kun davomida 2\u00a0020\u00a0000\u00a0so‘m xarajat tasdiqlandi, daromad yozuvi yo‘q."
    assert T(s, "en") == "During the day 2,020,000\u00a0UZS of expenses was approved; there are no income records."
    assert T(s, "ru") == "За день подтверждено расходов 2\u00a0020\u00a0000\u00a0сум, записей о доходах нет."
    assert T("Hafta davomida 21 ta yangi hodisa qayd etildi, 3 tasi kritik.", "ru") == "За неделю зафиксировано 21 новое событие, из них критических: 3."
    assert T("Hafta davomida 12 ta yangi hodisa qayd etildi, kritigi yo‘q.", "ru") == "За неделю зафиксировано 12 новых событий, критических нет."


@pytest.mark.parametrize("lang", ["ru", "en"])
def test_report_pdf_xlsx_telegram_speak_one_language(d, db, lang):
    r = db.scalars(select(m.Report).where(m.Report.org_id == d.org.id, m.Report.kind == "weekly").limit(1)).one()
    mark = {"ru": ("Недельный анализ", "Рекомендуемые действия", "ДЕМО-ОТЧЁТ", "сум"), "en": ("Weekly analysis", "Recommended actions", "DEMO REPORT", "UZS")}[lang]
    pdf = pdf_text(d.get(f"/api/v1/reports/{r.id}/pdf?lang={lang}").content)
    assert all(x in pdf for x in mark), [x for x in mark if x not in pdf]
    assert not re.search(r"Hodisalar|Xarajat|Davomat|so‘m|Tavsiya|Kechikish", pdf)
    wb = load_workbook(io.BytesIO(d.get(f"/api/v1/reports/{r.id}/xlsx?lang={lang}").content))
    assert wb.sheetnames[0] == {"ru": "Вывод", "en": "Summary"}[lang] and not {"Daromad", "Xarajat", "Davomat"} & set(wb.sheetnames)
    f = [c.value for row in wb.worksheets[0].iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("=")]
    assert f and all(q in wb.sheetnames for x in f for q in re.findall(r"'([^']+)'!", x))            # formulalar tarjima qilingan varaqlarga qaraydi
    v = view(r, FULL, lang)
    t = telegram(v, lang=lang)
    assert mark[0] in t and mark[3] in t and not re.search(r"Hodisalar|Xarajat|Natija|so‘m", t) and len(t) <= 900
    uz = view(r, FULL, "uz")
    assert [x["value"] for x in v["metrics"]] == [x["value"] for x in uz["metrics"]] and v["source"]["digest"] == uz["source"]["digest"]      # bitta nusxa, faqat til boshqa


def test_telegram_alert_is_in_the_managers_language(a, anon):
    R = m.TelegramRecipient
    for i, (role, lang) in enumerate((("manager", "ru"), ("director", "en"), ("owner", None))):
        a.users[role].language = lang
        a.db.add(R(org_id=a.org.id, chat_id=100 + i, user_id=a.users[role].id, display_name=role, source="link", min_severity="info"))
    a.db.commit()
    bot = a.key("bot")
    send(anon, a.key("ingest"), vaqt=at(23, 30).isoformat())
    got = {x["chat_id"]: x for x in anon.post("/api/v1/bot/notifications/lease", json={}, headers=bot).json()["items"]}
    assert "Камера: Ombor A kamera" in got[100]["text"] and "Уровень риска: 🔴 Высокий" in got[100]["text"] and got[100]["lang"] == "ru"
    assert "Camera: Ombor A kamera" in got[101]["text"] and "Status: New" in got[101]["text"]
    assert "Kamera: Ombor A kamera" in got[102]["text"] and "Holat: Yangi" in got[102]["text"]
    assert anon.post("/api/v1/bot/heartbeat", json={"telegram_ok": True}, headers=bot).json()["chat_langs"] == {"100": "ru", "101": "en", "102": "uz"}
    assert anon.get("/api/v1/bot/report?chat_id=100&kind=latest", headers=bot).json()["text"] == got[100]["text"]


def test_ai_rules_are_as_strict_in_every_language(d, db):
    r = db.scalars(select(m.Report).where(m.Report.org_id == d.org.id, m.Report.kind == "weekly").limit(1)).one()
    M = r.data["scopes"]["all"]["metrics"]
    k = "revenue"
    word = {"ru": ("вырос", "снизился"), "en": ("rose", "fell")}
    direction = (narrate.change(k, M[k]) or {}).get("direction")
    if direction in ("up", "down"):
        good, bad = (0, 1) if direction == "up" else (1, 0)
        assert narrate.check("Доход за период {revenue.diff} — показатель %s." % word["ru"][good], M, "ru")
        for lang, t in (("ru", "Доход за период %s: {revenue}."), ("en", "Income for the period %s to {revenue}.")):
            with pytest.raises(narrate.Bad, match="yo'nalishi"):
                narrate.check(t % word[lang][bad], M, lang)
    for lang, t in (("ru", "Сотрудник украл товар со склада."), ("en", "An employee is guilty of theft here."), ("ru", "Точность распознавания высокая."), ("en", "The accuracy of the camera is high."), ("ru", "Два события остались без решения."),
                    ("en", "Three events are still open today."), ("ru", "Следует уволить сотрудника смены."), ("en", "Net profit was good in this period."), ("en", "There were 7 events in total.")):
        with pytest.raises(narrate.Bad):
            narrate.check(t, M, lang)
    for lang in i18n.LANGS:
        assert "<<" not in ai.system(lang) and "{key.prev}" in ai.system(lang)

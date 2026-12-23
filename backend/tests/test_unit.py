from datetime import date, datetime, time
from decimal import Decimal as D
from types import SimpleNamespace as NS

import pytest

from app import models as m
from app.errors import AppError
from app.orgsettings import OrgSettings
from app.services import attendance as att, documents_import as imp, events, payroll, reconciliation as rec
from app.timeutil import TASHKENT

CFG = OrgSettings()
DAY = m.Shift(start_time=time(8), end_time=time(17), break_minutes=60, grace_minutes=10, work_days=[1, 2, 3, 4, 5, 6])
NIGHT = m.Shift(start_time=time(22), end_time=time(6), break_minutes=30, grace_minutes=10, work_days=[1, 2, 3, 4, 5])


def t(day, h, mi=0):
    return datetime(2026, 12, day, h, mi, tzinfo=TASHKENT)  # 2026-12-21 dushanba, 20 yakshanba


class TestAttendance:
    @pytest.mark.parametrize("cin,cout,late,reg,ot", [
        ((21, 8), (21, 17), 0, 480, 0),
        ((21, 8, 10), (21, 17), 0, 470, 0),       # grace ichida
        ((21, 8, 18), (21, 17), 18, 462, 0),      # grace dan oshdi: to'liq 18 daqiqa
        ((21, 7, 30), (21, 17), 0, 480, 0),       # erta kelish haq to'lanmaydi
        ((21, 8), (21, 17, 29), 0, 480, 0),       # 30 daqiqadan kam — qo'shimcha emas
        ((21, 8), (21, 19), 0, 480, 120),
        ((21, 8), (21, 12), 0, 240, 0),           # qisqa kun: tanaffus ayirilmaydi
        ((20, 9), (20, 15), 0, 0, 300),           # yakshanba: hammasi qo'shimcha
        ((21, 18), (21, 20), 540, 0, 120),        # smenadan keyin kelgan
    ])
    def test_day_shift(self, cin, cout, late, reg, ot):
        c = att.compute(DAY, t(*cin), t(*cout), CFG)
        assert (c.late_minutes, c.regular_minutes, c.overtime_minutes) == (late, reg, ot)

    def test_night_shift_belongs_to_previous_day(self):
        c = att.compute(NIGHT, t(22, 0, 30), t(22, 6), CFG)
        assert c.work_date == date(2026, 12, 21) and c.late_minutes == 150 and c.regular_minutes == 330
        full = att.compute(NIGHT, t(21, 22), t(22, 7), CFG)
        assert (full.work_date, full.regular_minutes, full.overtime_minutes) == (date(2026, 12, 21), 450, 60)

    def test_open_record_counts_nothing(self):
        c = att.compute(DAY, t(21, 8, 30), None, CFG)
        assert (c.late_minutes, c.regular_minutes, c.overtime_minutes) == (30, 0, 0)

    def test_without_shift(self):
        assert att.compute(None, t(21, 9), t(21, 12, 30), CFG).regular_minutes == 210


class TestPayroll:
    """Kunbay hisob: soat pulga hech qachon ko'paytirilmaydi."""
    day = staticmethod(lambda d, mins=480: payroll.Day(date(2026, 12, d), mins))
    daily = staticmethod(lambda amount, since=date(2026, 1, 1): payroll.Rate(since, "daily", D(amount)))
    salary = staticmethod(lambda amount, since=date(2026, 1, 1): payroll.Rate(since, "monthly_by_days", D(amount)))

    def test_daily_rate_times_days(self):
        c = payroll.calculate([self.day(d) for d in range(1, 20)], [self.daily(200_000)], CFG)
        assert (c.days, c.full, c.half, c.base) == (19, 19, 0, 3_800_000) and c.lines == [{"mode": "daily", "rate": "200000", "salary": None, "norm": None, "month": None, "days": "19"}]

    def test_long_hours_do_not_change_pay(self):
        a, b = (payroll.calculate([self.day(1, m)], [self.daily(200_000)], CFG).base for m in (360, 900))
        assert a == b == 200_000

    def test_full_half_and_too_short(self):
        w = [payroll.weight(m, CFG) for m in (360, 359, 180, 179, 0)]
        assert w == [1, D("0.5"), D("0.5"), 0, 0]
        c = payroll.calculate([self.day(1), self.day(2, 200), self.day(3, 60)], [self.daily(200_000)], CFG)
        assert (c.days, c.full, c.half, c.short, c.base) == (D("1.5"), 1, 1, 1, 300_000)
        strict = OrgSettings(full_day_minutes=480, half_day_minutes=240)
        assert [payroll.weight(m, strict) for m in (479, 239)] == [D("0.5"), 0]

    def test_two_records_on_one_day_are_one_day(self):
        c = payroll.calculate([self.day(1, 200), self.day(1, 200)], [self.daily(100_000)], CFG)
        assert (c.days, c.base) == (1, 100_000)

    def test_monthly_salary_split_by_working_days(self):
        """Dekabr 2026: dushanba-shanba 27 ish kuni."""
        assert payroll.month_norm(date(2026, 12, 5), payroll.WEEK) == 27 and payroll.month_norm(date(2026, 12, 5), [1, 2, 3, 4, 5]) == 23
        full = payroll.calculate([self.day(d) for d in range(1, 32) if date(2026, 12, d).isoweekday() != 7], [self.salary(5_000_000)], CFG)
        assert full.base == 5_000_000                                     # to'liq oy = to'liq maosh, yaxlitlashdan yo'qolmaydi
        c = payroll.calculate([self.day(d) for d in (1, 2, 3)], [self.salary(5_400_000)], CFG)
        assert c.base == 600_000 and c.lines[0]["norm"] == 27 and c.lines[0]["rate"] == "200000"

    def test_monthly_salary_over_two_months_uses_each_months_norm(self):
        c = payroll.calculate([payroll.Day(date(2026, 11, 30), 480), self.day(1)], [self.salary(2_700_000)], CFG)
        assert [x["norm"] for x in c.lines] == [25, 27] and c.base == 2_700_000 // 25 + 100_000

    def test_rate_change_mid_period(self):
        c = payroll.calculate([self.day(10), self.day(20)], [self.daily(150_000, date(2026, 12, 15)), self.daily(100_000)], CFG)
        assert c.base == 250_000 and len(c.lines) == 2
        c = payroll.calculate([self.day(10), self.day(21)], [self.salary(2_700_000, date(2026, 12, 15)), self.daily(80_000)], CFG)
        assert c.base == 180_000 and [x["mode"] for x in c.lines] == ["daily", "monthly_by_days"]

    def test_missing_rate(self):
        assert payroll.calculate([self.day(1)], [self.daily(1, date(2026, 12, 2))], CFG).missing_rate

    def test_decimal_rounding(self):
        assert payroll.calculate([self.day(1, 200)], [self.daily(1)], CFG).base == 1          # 0,5 → 1
        assert payroll.calculate([self.day(d) for d in (1, 2, 3)], [self.salary(100)], CFG).base == 11     # 100/27×3 = 11,1


class TestClassification:
    WH = NS(work_start=time(8), work_end=time(19), work_days=[1, 2, 3, 4, 5, 6])
    CAM = NS(zone_type="storage")

    def run(self, category="person_appeared", at=t(21, 12), cam=CAM, wh=WH, known=False, count=0, recon=""):
        title, sev, hits = events.classify(category, camera=cam, warehouse=wh, at=at, duty_known=known, duty_count=count, recon=recon)
        return sev, {h["rule"] for h in hits}

    def test_legacy_text_from_kamera_py(self):
        assert events.parse_legacy("Odam paydo bo'ldi (2 kishi)") == ("person_appeared", 2)
        assert events.parse_legacy("Odam paydo bo‘ldi (1 kishi)") == ("person_appeared", 1)
        assert events.parse_legacy("Odam kadrdan chiqib ketdi") == ("person_left", None)
        assert events.parse_legacy("Nimadir") == ("other", None)

    def test_person_in_working_hours_is_not_suspicious(self):
        assert self.run() == ("info", set())

    def test_after_hours(self):
        assert self.run(at=t(21, 22)) == ("critical", {"after_hours"})
        assert self.run(at=t(20, 12))[0] == "critical"  # yakshanba
        assert self.run(at=t(21, 19))[0] == "critical" and self.run(at=t(21, 8))[0] == "info"

    def test_person_left_never_alerts(self):
        assert self.run("person_left", at=t(21, 23)) == ("info", set())

    def test_restricted_and_nobody_on_duty(self):
        assert self.run(cam=NS(zone_type="restricted")) == ("warning", {"restricted_zone"})
        assert self.run(known=True) == ("warning", {"nobody_on_duty"})
        assert self.run(known=True, count=2) == ("info", set())

    def test_goods_without_document(self):
        assert self.run("goods_movement", recon="no_document") == ("warning", {"document_no_document"})
        assert self.run("goods_movement", recon="matched") == ("info", set())

    def test_unknown_camera_needs_attention(self):
        assert self.run(cam=None, wh=None) == ("warning", {"unknown_camera"})

    def test_overnight_warehouse(self):
        wh = NS(work_start=time(20), work_end=time(6), work_days=[1])
        assert events.in_working_hours(wh, t(21, 23)) and events.in_working_hours(wh, t(22, 3))
        assert not events.in_working_hours(wh, t(21, 3)) and not events.in_working_hours(wh, t(21, 12))


class TestReconciliation:
    def ev(self, **kw):
        base = dict(direction="outgoing", warehouse_id="w", occurred_at=t(21, 12), object_count=D(3), product_code="Q-1", employee_id=None)
        return NS(**{**base, **kw})

    def doc(self, n="1", qty=3, code="Q-1", at=t(21, 12, 10), **kw):
        base = dict(id=n, number=n, doc_type="outgoing", doc_date=at, has_time=True, warehouse_id="w", employee_id=None, employee=None, responsible_name=None,
                    lines=[NS(product_code=code, quantity=D(qty))])
        return NS(**{**base, **kw})

    def test_full_match(self):
        assert rec.decide(self.ev(), [self.doc()], 30).status == "matched"

    def test_no_document(self):
        assert rec.decide(self.ev(), [], 30).status == "no_document"
        assert rec.decide(self.ev(), [self.doc(at=t(21, 14))], 30).status == "no_document"
        assert rec.decide(self.ev(), [self.doc(warehouse_id="other")], 30).status == "no_document"

    def test_quantity_mismatch(self):
        assert rec.decide(self.ev(), [self.doc(qty=5)], 30).status == "mismatch"

    def test_name_and_quantity_alone_never_match(self):
        """Prototipdagi xato: ism + son mos kelsa tasdiqlangan edi."""
        r = rec.decide(self.ev(product_code=None, employee_id="e"), [self.doc(employee_id="e", employee=NS(full_name="A"))], 30)
        assert r.status == "manual_review" and "mahsulot kodi" in r.missing

    def test_insufficient_data(self):
        r = rec.decide(self.ev(direction=None, object_count=None, product_code=None), [self.doc()], 30)
        assert r.status == "manual_review" and r.candidates

    def test_document_without_time_is_manual(self):
        assert rec.decide(self.ev(), [self.doc(has_time=False, at=t(21, 0))], 30).status == "manual_review"

    def test_ambiguous(self):
        assert rec.decide(self.ev(), [self.doc("1"), self.doc("2")], 30).status == "manual_review"

    def test_other_employee_blocks_match(self):
        r = rec.decide(self.ev(employee_id="e1"), [self.doc(employee_id="e2", employee=NS(full_name="B"))], 30)
        assert r.status == "manual_review"

    def test_only_same_product_lines_are_counted(self):
        d = self.doc(lines=[NS(product_code="Q-1", quantity=D(3)), NS(product_code="Z", quantity=D(9))])
        assert rec.decide(self.ev(), [d], 30).status == "matched"


class TestImportParsing:
    @pytest.mark.parametrize("raw,exp", [("1 200,5", D("1200.500")), ("3", D("3.000")), (12.0, D("12.000"))])
    def test_qty(self, raw, exp):
        assert imp.parse_qty(raw) == exp

    @pytest.mark.parametrize("raw", ["", "abc", "-3", "0", "NaN", "Infinity", None])
    def test_bad_qty(self, raw):
        with pytest.raises(ValueError):
            imp.parse_qty(raw)

    def test_dates(self):
        assert imp.parse_dt("22.12.2026 14:30") == (t(22, 14, 30), True)
        assert imp.parse_dt("22.12.2026")[1] is False
        with pytest.raises(ValueError):
            imp.parse_dt("31.02.2026")

    def test_types(self):
        assert imp.parse_type("Реализация товаров и услуг") == "outgoing"
        assert imp.parse_type("Поступление товаров") == "incoming" and imp.parse_type("Chiqim") == "outgoing"

    def test_transitions_table(self):
        ev = NS(status="resolved", version=1)
        with pytest.raises(AppError):
            events.transition(None, ev, "confirmed", user_id=None, note="x", kind="other", channel="web")

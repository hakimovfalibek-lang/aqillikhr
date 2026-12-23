"""Ish haqi: kunbay. Faqat tasdiqlangan (verified) va yopilgan davomat kunlari hisoblanadi. To'lov bajarilmaydi.

kunlik stavka:   stavka × ishlangan kunlar + bonus − ushlanma
oylik maosh:     (maosh ÷ shu oydagi ish kunlari) × ishlangan kunlar + bonus − ushlanma

Soat faqat kunning to'liq (1) yoki yarim (0,5) ekanini aniqlaydi va intizom statistikasi bo'lib qoladi: pulga hech qachon ko'paytirilmaydi.
"""
import calendar
import uuid
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import models as m
from ..errors import conflict
from ..orgsettings import OrgSettings, org_settings
from ..timeutil import now

SOM = Decimal("1")
ZERO, HALF, FULL = Decimal(0), Decimal("0.5"), Decimal(1)
WEEK = (1, 2, 3, 4, 5, 6)      # smenasi belgilanmagan xodim uchun: dushanba-shanba


def money(x: Decimal) -> Decimal:
    """Butun so'mgacha yaxlitlash (0.5 yuqoriga)."""
    return x.quantize(SOM, ROUND_HALF_UP)


@dataclass(frozen=True)
class Day:
    work_date: date
    minutes: int           # shu kundagi hamma yozuvlar bo'yicha sof ish vaqti


@dataclass(frozen=True)
class Rate:
    since: date
    mode: str              # daily | monthly_by_days
    amount: Decimal        # kunlik stavka yoki oylik maosh


@dataclass
class Calc:
    days: Decimal = ZERO
    full: int = 0
    half: int = 0
    short: int = 0         # yarim kunlik chegaraga ham yetmagan, haq to'lanmaydigan kunlar
    base: Decimal = ZERO
    lines: list[dict] = field(default_factory=list)
    missing_rate: bool = False


def tidy(x: Decimal) -> Decimal:
    """19.0 → 19, 19.5 → 19.5"""
    return x.quantize(FULL) if x == x.to_integral() else x.normalize()


def weight(minutes: int, cfg: OrgSettings) -> Decimal:
    """To'liq kun 1, yarim kun 0,5, undan kam ishlangan kun 0."""
    return FULL if minutes >= cfg.full_day_minutes else HALF if minutes >= min(cfg.half_day_minutes, cfg.full_day_minutes) else ZERO


def rate_on(rates: list[Rate], day: date) -> Rate | None:
    return max((r for r in rates if r.since <= day), key=lambda r: r.since, default=None)


def workdays(start: date, end: date, week: tuple[int, ...] | list[int]) -> int:
    return sum((start + timedelta(days=i)).isoweekday() in week for i in range((end - start).days + 1))


def month_norm(day: date, week: tuple[int, ...] | list[int]) -> int:
    """Shu oydagi ish kunlari soni (xodim smenasi jadvali bo'yicha)."""
    return workdays(day.replace(day=1), day.replace(day=calendar.monthrange(day.year, day.month)[1]), week) or 1


def daily_price(r: Rate, day: date, week: tuple[int, ...] | list[int]) -> Decimal:
    return r.amount if r.mode == "daily" else r.amount / month_norm(day, week)


def calculate(days: list[Day], rates: list[Rate], cfg: OrgSettings, week: tuple[int, ...] | list[int] = WEEK) -> Calc:
    """Sof funksiya. Har kun o'sha kundagi stavka bilan; oylik maosh har oyning o'z ish kunlariga bo'linadi. Yaxlitlash faqat oxirida."""
    by_date: dict[date, int] = defaultdict(int)
    for d in days:
        by_date[d.work_date] += d.minutes
    c, groups = Calc(), {}
    for day, mins in sorted(by_date.items()):
        w = weight(mins, cfg)
        c.full, c.half, c.short, c.days = c.full + (w == FULL), c.half + (w == HALF), c.short + (w == ZERO), c.days + w
        if not w:
            continue
        r = rate_on(rates, day)
        if r is None:
            c.missing_rate = True
            continue
        norm = month_norm(day, week) if r.mode == "monthly_by_days" else None
        g = groups.setdefault((r.mode, r.amount, norm, (day.year, day.month) if norm else None), [ZERO, daily_price(r, day, week)])
        g[0] += w
    c.days = tidy(c.days)
    c.base = money(sum((n * price for n, price in groups.values()), ZERO))
    c.lines = [{"mode": mode, "rate": str(money(price)), "salary": str(amount) if norm else None, "norm": norm, "month": f"{ym[0]}-{ym[1]:02d}" if ym else None, "days": str(tidy(n))} for (mode, amount, norm, ym), (n, price) in groups.items()]
    return c


def week_of(e: m.Employee) -> list[int]:
    return list(e.shift.work_days) if e.shift else list(WEEK)


def rates_of(db: Session, org_id: uuid.UUID, ids: set[uuid.UUID] | None = None) -> dict[uuid.UUID, list[Rate]]:
    R, out = m.EmployeeRate, defaultdict(list)
    q = select(R).where(R.org_id == org_id)
    for r in db.scalars(q if ids is None else q.where(R.employee_id.in_(ids))):
        out[r.employee_id].append(Rate(r.effective_from, r.pay_mode, r.daily_rate if r.pay_mode == "daily" else r.monthly_salary))
    return out


def worked(db: Session, org_id: uuid.UUID, start: date, end: date, verified: bool = True, ids: set[uuid.UUID] | None = None) -> dict[uuid.UUID, list[Day]]:
    """Yopilgan davomat kunlari. verified=False: tasdiq kutayotganlari ham (faqat ko'rsatish uchun)."""
    A, out = m.AttendanceRecord, defaultdict(list)
    q = select(A.employee_id, A.work_date, A.regular_minutes + A.overtime_minutes).where(A.org_id == org_id, A.work_date.between(start, end), A.check_out_at.is_not(None),
                                                                                         A.verification == "verified" if verified else A.verification != "rejected")
    for eid, day, mins in db.execute(q if ids is None else q.where(A.employee_id.in_(ids))):
        out[eid].append(Day(day, mins))
    return out


def month_summary(db: Session, org: m.Organization, emps: list[m.Employee], day: date) -> dict[uuid.UUID, dict]:
    """Shu oy holati: ishlangan kunlar / reja va hozirgacha hisoblangan asosiy ish haqi (bonus va ushlanmasiz)."""
    cfg, ids = org_settings(org), {e.id for e in emps}
    a, b = day.replace(day=1), day.replace(day=calendar.monthrange(day.year, day.month)[1])
    sure, every, rates = worked(db, org.id, a, b, ids=ids), worked(db, org.id, a, b, False, ids), rates_of(db, org.id, ids)
    out = {}
    for e in emps:
        c, all_ = calculate(sure[e.id], rates[e.id], cfg, week_of(e)), calculate(every[e.id], rates[e.id], cfg, week_of(e))
        out[e.id] = {"days_worked": c.days, "full_days": c.full, "half_days": c.half, "norm_days": workdays(a, b, week_of(e)), "pending_days": tidy(max(ZERO, all_.days - c.days)), "base": c.base, "missing_rate": c.missing_rate}
    return out


def recalculate(db: Session, period: m.PayrollPeriod) -> None:
    if period.status != "draft":
        raise conflict("Yakunlangan davrni qayta hisoblab bo‘lmaydi.", "finalized")
    A, org_id = m.AttendanceRecord, period.org_id
    cfg, period.method = org_settings(db.get(m.Organization, org_id)), "daily"      # 2.2 dan qolgan qoralama ham shu yerda kunbayga o'tadi
    in_period = (A.org_id == org_id, A.work_date.between(period.start_date, period.end_date))
    days = worked(db, org_id, period.start_date, period.end_date)
    stat = {i: (r, o) for i, r, o in db.execute(select(A.employee_id, func.sum(A.regular_minutes), func.sum(A.overtime_minutes)).where(*in_period, A.verification == "verified", A.check_out_at.is_not(None)).group_by(A.employee_id))}
    adj: dict[uuid.UUID, dict[str, Decimal]] = defaultdict(lambda: {"bonus": ZERO, "deduction": ZERO})
    for x in db.scalars(select(m.PayrollAdjustment).where(m.PayrollAdjustment.period_id == period.id)):
        adj[x.employee_id][x.kind] += x.amount
    rates = rates_of(db, org_id)

    warnings: list[dict] = []
    ids = set(days) | set(adj)
    period.records.clear()
    db.flush()
    for emp in db.scalars(select(m.Employee).where(m.Employee.org_id == org_id, m.Employee.id.in_(ids)).order_by(m.Employee.full_name)):
        c = calculate(days[emp.id], rates[emp.id], cfg, week_of(emp))
        bonus, ded = adj[emp.id]["bonus"], adj[emp.id]["deduction"]
        total = c.base + bonus - ded
        if c.missing_rate:
            warnings.append({"code": "missing_rate", "blocking": True, "employee_id": str(emp.id),
                             "text": f"{emp.full_name}: ayrim ish kunlari uchun stavka kiritilmagan."})
        if c.short:
            warnings.append({"code": "short_days", "blocking": False, "employee_id": str(emp.id),
                             "text": f"{emp.full_name}: {c.short} kun yarim kunlik chegaradan kam ishlangan, haq hisoblanmadi."})
        if total < 0:
            warnings.append({"code": "negative_total", "blocking": True, "employee_id": str(emp.id),
                             "text": f"{emp.full_name}: ushlanma hisoblangan summadan katta."})
        period.records.append(m.PayrollRecord(
            org_id=org_id, employee_id=emp.id, employee_code=emp.code, employee_name=emp.full_name, position=emp.position,
            days_worked=c.days, full_days=c.full, half_days=c.half, norm_days=workdays(period.start_date, period.end_date, week_of(emp)),
            regular_minutes=stat.get(emp.id, (0, 0))[0], overtime_minutes=stat.get(emp.id, (0, 0))[1], rates=c.lines, base_amount=c.base, overtime_amount=ZERO, bonus_amount=bonus, deduction_amount=ded, total_amount=total))
    pending = db.scalar(select(func.count()).where(*in_period, A.verification == "pending"))
    still_open = db.scalar(select(func.count()).where(*in_period, A.verification != "rejected", A.check_out_at.is_(None)))
    if pending:
        warnings.append({"code": "pending", "blocking": True, "text": f"{pending} ta davomat yozuvi tasdiqlanmagan. Tasdiqlang yoki rad eting."})
    if still_open:
        warnings.append({"code": "open", "blocking": True, "text": f"{still_open} ta yozuvda chiqish vaqti yo‘q. Tuzating yoki rad eting."})
    period.warnings, period.calculated_at = warnings, now()
    db.flush()


def locked_for(db: Session, org_id: uuid.UUID, day: date) -> bool:
    P = m.PayrollPeriod
    return db.scalar(select(P.id).where(P.org_id == org_id, P.status == "finalized", P.start_date <= day, P.end_date >= day).limit(1)) is not None


def ensure_unlocked(db: Session, org_id: uuid.UUID, *dates: date) -> None:
    for d in dates:
        if locked_for(db, org_id, d):
            raise conflict(f"{d:%d.%m.%Y} sanasi yakunlangan ish haqi davriga kiradi. Davomatni o‘zgartirib bo‘lmaydi.", "payroll_locked")

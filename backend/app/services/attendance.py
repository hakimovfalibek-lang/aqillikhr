"""Davomat hisobi. Qoidalar docs/ISH_HAQI_QOIDALARI bo'limida (README) tushuntirilgan."""
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .. import models as m
from ..errors import AppError, conflict, invalid
from ..orgsettings import OrgSettings
from ..timeutil import TASHKENT, fmt, local, now
from . import alerts

MAX_SHIFT = timedelta(hours=20)
DOUBLE_SCAN = timedelta(minutes=2)


@dataclass(frozen=True)
class Computed:
    work_date: date
    late_minutes: int
    regular_minutes: int
    overtime_minutes: int


def minutes(td: timedelta) -> int:
    return max(0, int(td.total_seconds() // 60))


def shift_date(shift: m.Shift | None, check_in: datetime) -> date:
    """Tungi smenada yarim tundan keyingi kirish oldingi kun smenasiga tegishli."""
    t = local(check_in)
    if shift and shift.start_time > shift.end_time and t.time() < shift.end_time:
        return t.date() - timedelta(days=1)
    return t.date()


def shift_window(shift: m.Shift, day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, shift.start_time, tzinfo=TASHKENT)
    end_day = day + timedelta(days=1) if shift.end_time < shift.start_time else day
    return start, datetime.combine(end_day, shift.end_time, tzinfo=TASHKENT)


def compute(shift: m.Shift | None, check_in: datetime, check_out: datetime | None, cfg: OrgSettings) -> Computed:
    """Sof funksiya.

    - Kechikish: ruxsat etilgan daqiqadan (grace) oshsa, to'liq kechikish daqiqasi yoziladi.
    - Oddiy soat: smena oynasi bilan kesishma, tanaffus ayirilgan holda. Erta kelish haq to'lanmaydi.
    - Qo'shimcha: smena tugaganidan keyingi vaqt, minimal chegaradan oshsa. Dam olish kunida — hammasi.
    """
    day = shift_date(shift, check_in)
    if shift is None:
        return Computed(day, 0, minutes(check_out - check_in) if check_out else 0, 0)
    start, end = shift_window(shift, day)
    workday = day.isoweekday() in shift.work_days
    late = 0
    if workday:
        raw = minutes(min(check_in, end) - start)
        late = raw if raw > shift.grace_minutes else 0
    if check_out is None:
        return Computed(day, late, 0, 0)

    def less_break(mins: int) -> int:
        return max(0, mins - shift.break_minutes) if mins >= cfg.break_threshold_minutes else mins

    if not workday:
        return Computed(day, 0, 0, less_break(minutes(check_out - check_in)))
    regular = less_break(minutes(min(check_out, end) - max(check_in, start)))
    overtime = minutes(check_out - max(end, check_in))
    return Computed(day, late, regular, overtime if overtime >= cfg.overtime_min_minutes else 0)


def recompute(rec: m.AttendanceRecord, shift: m.Shift | None, cfg: OrgSettings) -> None:
    c = compute(shift, rec.check_in_at, rec.check_out_at, cfg)
    rec.work_date, rec.late_minutes = c.work_date, c.late_minutes
    rec.regular_minutes, rec.overtime_minutes = c.regular_minutes, c.overtime_minutes


def validate_times(db: Session, employee_id: uuid.UUID, check_in: datetime, check_out: datetime | None,
                   exclude: uuid.UUID | None = None) -> None:
    limit = now() + timedelta(minutes=5)
    if check_in > limit:
        raise invalid("check_in_at", "Kirish vaqti kelajakda bo‘lishi mumkin emas.")
    if check_out:
        if check_out <= check_in:
            raise invalid("check_out_at", "Chiqish vaqti kirishdan keyin bo‘lishi kerak.")
        if check_out > limit:
            raise invalid("check_out_at", "Chiqish vaqti kelajakda bo‘lishi mumkin emas.")
        if check_out - check_in > MAX_SHIFT:
            raise invalid("check_out_at", "Bitta smena 20 soatdan oshmasligi kerak.")
    A = m.AttendanceRecord
    # Chiqishi yo'q yozuv o'z boshlanish nuqtasi sifatida qaraladi (kelajakni band qilmaydi)
    q = select(A).where(A.employee_id == employee_id, A.verification != "rejected",
                        A.check_in_at < (check_out or check_in + timedelta(minutes=1)),
                        or_(A.check_out_at > check_in, A.check_out_at.is_(None) & (A.check_in_at >= check_in)))
    if exclude:
        q = q.where(A.id != exclude)
    clash = db.scalars(q.limit(1)).first()
    if clash:
        raise conflict(f"Bu vaqt oralig‘i boshqa davomat yozuvi bilan kesishadi ({fmt(clash.check_in_at)}).", "overlap")


def lock_employee(db: Session, org_id: uuid.UUID, employee_id: uuid.UUID) -> m.Employee:
    emp = db.scalars(select(m.Employee).where(m.Employee.id == employee_id, m.Employee.org_id == org_id)
                     .with_for_update(of=m.Employee)).first()
    if not emp:
        raise AppError(404, "not_found", "Xodim topilmadi.")
    return emp


def find_open(db: Session, employee_id: uuid.UUID, at: datetime) -> m.AttendanceRecord | None:
    A = m.AttendanceRecord
    return db.scalars(select(A).where(A.employee_id == employee_id, A.check_out_at.is_(None), A.verification != "rejected",
                                      A.check_in_at > at - MAX_SHIFT, A.check_in_at <= at)
                      .order_by(A.check_in_at.desc())).first()


def clock(db: Session, org: m.Organization, cfg: OrgSettings, employee_id: uuid.UUID, *, at: datetime, method: str,
          verified_by: uuid.UUID | None = None, verified: bool = True, action: str = "auto",
          note: str | None = None) -> tuple[m.AttendanceRecord, str]:
    """Kirish yoki chiqishni yozadi. Qaytaradi: (yozuv, 'in' | 'out')."""
    emp = lock_employee(db, org.id, employee_id)
    if emp.status != "active":
        raise conflict("Xodim faol holatda emas.", "employee_inactive")
    rec = find_open(db, emp.id, at)
    if action == "auto":
        action = "out" if rec else "in"
    stamp = now() if verified else None
    if action == "in":
        if rec:
            raise conflict(f"{emp.full_name} allaqachon smenada ({fmt(rec.check_in_at, '%H:%M')} dan).", "already_in")
        validate_times(db, emp.id, at, None)
        rec = m.AttendanceRecord(org_id=org.id, employee_id=emp.id, warehouse_id=emp.warehouse_id, shift_id=emp.shift_id,
                                 check_in_at=at, check_in_method=method, note=note, work_date=local(at).date(),
                                 verification="verified" if verified else "pending", verified_by=verified_by, verified_at=stamp)
        recompute(rec, emp.shift, cfg)
        db.add(rec)
    else:
        if not rec:
            raise conflict(f"{emp.full_name} uchun ochiq smena topilmadi.", "not_in")
        if at - rec.check_in_at < DOUBLE_SCAN:
            raise conflict("Kirish hozirgina qayd etildi. Kamida 2 daqiqadan keyin chiqish mumkin.", "double_scan")
        validate_times(db, emp.id, rec.check_in_at, at, exclude=rec.id)
        rec.check_out_at, rec.check_out_method = at, method
        if not verified:
            rec.verification, rec.verified_by, rec.verified_at = "pending", None, None
        if note:
            rec.note = note
        recompute(rec, rec.shift, cfg)
    db.flush()
    if action == "in" and rec.late_minutes:
        alerts.push(db, org, "attendance", "warning", f"{emp.full_name} kechikdi", f"{rec.late_minutes} daqiqa, {fmt(at, '%H:%M')} da keldi", "/davomat", "attendance.view", f"late:{emp.id}:{rec.work_date}")
    return rec, action


def on_duty(db: Session, org_id: uuid.UUID, warehouse_id: uuid.UUID | None, at: datetime) -> list[m.AttendanceRecord]:
    """Berilgan lahzada smenada bo'lgan xodimlar (rad etilgan yozuvlarsiz)."""
    A = m.AttendanceRecord
    q = select(A).where(A.org_id == org_id, A.verification != "rejected", A.check_in_at <= at,
                        A.check_in_at > at - MAX_SHIFT, or_(A.check_out_at.is_(None), A.check_out_at >= at))
    if warehouse_id:
        q = q.where(A.warehouse_id == warehouse_id)
    return list(db.scalars(q.order_by(A.check_in_at)))


def attendance_in_use(db: Session, org_id: uuid.UUID, warehouse_id: uuid.UUID, at: datetime) -> bool:
    A = m.AttendanceRecord
    return db.scalar(select(A.id).where(A.org_id == org_id, A.warehouse_id == warehouse_id,
                                        A.check_in_at.between(at - timedelta(days=7), at)).limit(1)) is not None

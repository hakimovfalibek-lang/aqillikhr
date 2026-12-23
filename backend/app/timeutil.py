from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

TASHKENT = ZoneInfo("Asia/Tashkent")


def now() -> datetime:
    return datetime.now(timezone.utc)


def today() -> date:
    return now().astimezone(TASHKENT).date()


def local(dt: datetime) -> datetime:
    return dt.astimezone(TASHKENT)


def aware(dt: datetime) -> datetime:
    """Vaqt mintaqasi ko'rsatilmagan bo'lsa Toshkent vaqti deb qabul qilinadi."""
    return dt if dt.tzinfo else dt.replace(tzinfo=TASHKENT)


def day_bounds(d: date) -> tuple[datetime, datetime]:
    start = datetime.combine(d, time.min, tzinfo=TASHKENT)
    return start, start + timedelta(days=1)


def fmt(dt: datetime | None, pattern: str = "%d.%m.%Y %H:%M") -> str:
    return local(dt).strftime(pattern) if dt else "—"

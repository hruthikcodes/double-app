"""Injectable clock. Always use `clock.now()` instead of `datetime.now()`.

Tests move time forward with `advance()`; production never changes the offset.
"""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

_offset = timedelta(0)


def now() -> datetime:
    return datetime.now(UTC) + _offset


def advance(delta: timedelta) -> None:
    global _offset
    _offset += delta


def reset() -> None:
    global _offset
    _offset = timedelta(0)


def to_ist(dt: datetime) -> datetime:
    return dt.astimezone(IST)


def ist_today_bounds(at: datetime | None = None) -> tuple[datetime, datetime]:
    """UTC [start, end) of the Asia/Kolkata calendar day containing `at` (default: now)."""
    local = to_ist(at or now())
    start = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return start.astimezone(UTC), (start + timedelta(days=1)).astimezone(UTC)


def ist_midnight(day: date) -> datetime:
    """When that day begins in India, in UTC."""
    return datetime.combine(day, time.min, tzinfo=IST).astimezone(UTC)


def period_of(dt: datetime) -> str:
    """Reporting period (YYYY-MM) of a timestamp, in India time."""
    return to_ist(dt).strftime("%Y-%m")


def period_bounds(period: str) -> tuple[datetime, datetime]:
    """UTC [start, end) of an IST calendar month given as YYYY-MM."""
    year, month = (int(p) for p in period.split("-"))
    start = datetime(year, month, 1, tzinfo=IST)
    end = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=IST)
    return start.astimezone(UTC), end.astimezone(UTC)

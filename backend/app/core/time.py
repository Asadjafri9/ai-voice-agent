"""Timezone helpers. Storage is always UTC; display uses the business IANA timezone."""

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def business_tz(timezone_name: str) -> ZoneInfo:
    return ZoneInfo(timezone_name)


def local_day_bounds(timezone_name: str, day: date) -> tuple[datetime, datetime]:
    """UTC instants bounding the given local calendar day in the business timezone."""
    tz = business_tz(timezone_name)
    start = datetime.combine(day, time.min, tzinfo=tz).astimezone(timezone.utc)
    end = datetime.combine(day + timedelta(days=1), time.min, tzinfo=tz).astimezone(timezone.utc)
    return start, end


def today_local(timezone_name: str) -> date:
    return utc_now().astimezone(business_tz(timezone_name)).date()


def to_local(value: datetime, timezone_name: str) -> datetime:
    return ensure_utc(value).astimezone(business_tz(timezone_name))


def local_label(start: datetime, end: datetime, timezone_name: str) -> str:
    """Human label like 'Mon, Sep 22, 9:00 AM - 11:00 AM'."""
    local_start = to_local(start, timezone_name)
    local_end = to_local(end, timezone_name)
    return f"{local_start:%a, %b} {local_start.day}, {local_start:%-I:%M %p} - {local_end:%-I:%M %p}"


def parse_local_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value.strip())
    except (ValueError, AttributeError):
        return None


def parse_instant(value) -> datetime | None:
    """Parse ISO-8601 or epoch values into an aware UTC datetime."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return ensure_utc(value)
    if isinstance(value, (int, float)):
        number = float(value)
        if number > 1e12:  # milliseconds
            number /= 1000.0
        return datetime.fromtimestamp(number, timezone.utc)
    if isinstance(value, str):
        text = value.strip()
        try:
            return ensure_utc(datetime.fromisoformat(text.replace("Z", "+00:00")))
        except ValueError:
            try:
                return parse_instant(float(text))
            except ValueError:
                return None
    return None


def iso(value: datetime | None) -> str | None:
    return ensure_utc(value).isoformat() if value else None

"""Availability logic: service-area checks, slot queries, admin slot management.

All scheduling semantics use the business IANA timezone — the administrator's
browser timezone is never consulted. Slots are stored as UTC instants.
"""

import re
from datetime import date, datetime, time, timedelta, timezone

from pymongo.asynchronous.database import AsyncDatabase

from app.core.errors import AppError, not_found, validation_error
from app.core.time import (
    business_tz,
    ensure_utc,
    local_day_bounds,
    local_label,
    parse_local_date,
    to_local,
    today_local,
    utc_now,
)
from app.repositories import services_repo, slots

ZIP_RE = re.compile(r"^\d{5}$")
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def normalize_zip(raw: str) -> str | None:
    if not isinstance(raw, str):
        return None
    digits = re.sub(r"[\s\-.]", "", raw.strip())
    return digits if ZIP_RE.match(digits) else None


def check_service_area(business: dict, raw_zip: str) -> tuple[bool, str | None, str | None]:
    """Returns (allowed, normalized_zip, error_code)."""
    normalized = normalize_zip(raw_zip)
    if normalized is None:
        return False, None, "INVALID_ZIP_CODE"
    if normalized not in (business.get("service_zip_codes") or []):
        return False, normalized, "OUTSIDE_SERVICE_AREA"
    return True, normalized, None


async def get_available_slots(
    db: AsyncDatabase, business: dict, service_slug: str, preferred_date: str, limit: int = 5
) -> list[dict]:
    service = await services_repo.get_by_slug(db, business["_id"], service_slug or "")
    if not service or not service.get("active"):
        raise validation_error("UNKNOWN_SERVICE", "That service is not available.")

    tz = business["timezone"]
    if preferred_date:
        day = parse_local_date(preferred_date)
        if day is None:
            raise validation_error("INVALID_DATE", "Please provide a date like 2026-09-18.")
    else:
        day = today_local(tz)
    today = today_local(tz)
    if day < today:
        raise validation_error(
            "PAST_DATE",
            f"That date has already passed. Today's date is {today.isoformat()} ({today:%A}) — retry with a date on or after today.",
        )

    start_utc, end_utc = local_day_bounds(tz, day)
    now = utc_now()
    if start_utc < now:
        start_utc = now

    found = await slots.find_available(db, business["_id"], start_utc, end_utc, limit=limit)
    return [slot_view(slot, tz) for slot in found]


def slot_state(slot: dict) -> str:
    """Open (bookable), Full (capacity reached), Closed (admin-disabled)."""
    if not slot.get("enabled", True):
        return "closed"
    if slot.get("booked_count", 0) >= slot.get("capacity", 1):
        return "full"
    return "open"


def slot_view(slot: dict, timezone_name: str) -> dict:
    return {
        "slot_id": str(slot["_id"]),
        "start_at": ensure_utc(slot["start_at"]).isoformat(),
        "end_at": ensure_utc(slot["end_at"]).isoformat(),
        "local_date": to_local(slot["start_at"], timezone_name).date().isoformat(),
        "label": local_label(slot["start_at"], slot["end_at"], timezone_name),
        "remaining": slot["capacity"] - slot["booked_count"],
        "state": slot_state(slot),
    }


def _parse_local_time(value: str) -> time | None:
    try:
        hour, minute = str(value).strip().split(":")[:2]
        return time(int(hour), int(minute))
    except (ValueError, TypeError):
        return None


def local_window_to_utc(timezone_name: str, date_str: str, start_time: str, end_time: str) -> tuple[datetime, datetime]:
    """Convert business-local date + HH:MM times into UTC instants."""
    day = parse_local_date(date_str or "")
    start = _parse_local_time(start_time or "")
    end = _parse_local_time(end_time or "")
    if day is None or start is None or end is None:
        raise validation_error("INVALID_WINDOW", "Provide a date and start/end times like 09:00.")
    tz = business_tz(timezone_name)
    local_start = datetime.combine(day, start, tzinfo=tz)
    local_end = datetime.combine(day, end, tzinfo=tz)
    return local_start.astimezone(timezone.utc), local_end.astimezone(timezone.utc)


def _working_hours_for(business: dict, day: date) -> tuple[time, time] | None:
    hours = (business.get("working_hours") or {}).get(WEEKDAYS[day.weekday()])
    if not hours:
        return None
    open_t = _parse_local_time(hours.get("open"))
    close_t = _parse_local_time(hours.get("close"))
    if open_t is None or close_t is None:
        return None
    return open_t, close_t


def _within_working_hours(business: dict, start_utc: datetime, end_utc: datetime) -> bool:
    hours_config = business.get("working_hours") or {}
    if not hours_config:
        return True  # no configured hours means no constraint
    tz = business["timezone"]
    local_start = to_local(start_utc, tz)
    local_end = to_local(end_utc, tz)
    hours = _working_hours_for(business, local_start.date())
    if hours is None:
        return False
    open_t, close_t = hours
    return local_start.date() == local_end.date() and local_start.time() >= open_t and local_end.time() <= close_t


async def _min_service_duration(db: AsyncDatabase, business_id) -> int | None:
    services = await services_repo.list_active(db, business_id)
    durations = [s.get("duration_minutes") for s in services if s.get("duration_minutes")]
    return min(durations) if durations else None


async def create_slot(
    db: AsyncDatabase,
    business: dict,
    start_at: datetime | None,
    end_at: datetime | None,
    capacity: int,
    *,
    date: str | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    allow_outside_hours: bool = False,
) -> dict:
    tz = business["timezone"]
    if date:
        start_at, end_at = local_window_to_utc(tz, date, start_time or "", end_time or "")
    start_at, end_at = ensure_utc(start_at), ensure_utc(end_at)

    if end_at <= start_at:
        raise validation_error("INVALID_WINDOW", "The slot end must be after the start.")
    if start_at <= utc_now():
        raise validation_error("PAST_SLOT", "Availability slots must start in the future.")

    if not allow_outside_hours and not _within_working_hours(business, start_at, end_at):
        raise validation_error(
            "OUTSIDE_WORKING_HOURS",
            "That window is outside the business's working hours. Confirm to create it anyway.",
        )

    min_duration = await _min_service_duration(db, business["_id"])
    if min_duration and (end_at - start_at) < timedelta(minutes=min_duration):
        raise validation_error(
            "SLOT_TOO_SHORT",
            f"That window is too short — the shortest service takes {min_duration} minutes.",
        )

    conflict = await slots.find_overlap(db, business["_id"], start_at, end_at)
    if conflict is not None:
        raise AppError(
            "SLOT_OVERLAP",
            "That window overlaps an existing slot.",
            http_status=409,
        ) from None

    slot = await slots.create_slot(db, business["_id"], start_at, end_at, capacity)
    if slot is None:
        raise AppError("SLOT_EXISTS", "A slot already exists for that exact window.", http_status=409)
    return slot


async def update_slot(db: AsyncDatabase, business_id, slot_id: str, patch: dict) -> dict:
    slot = await slots.get_by_id(db, business_id, slot_id)
    if slot is None:
        raise not_found("Availability slot")
    update: dict = {}
    if "enabled" in patch and patch["enabled"] is not None:
        # Closing a slot stops new bookings; existing appointments are unaffected.
        update["enabled"] = bool(patch["enabled"])
    if "capacity" in patch and patch["capacity"] is not None:
        if patch["capacity"] < slot["booked_count"]:
            raise AppError(
                "CAPACITY_BELOW_BOOKINGS",
                "Capacity cannot be reduced below the number of existing bookings.",
                http_status=409,
            )
        update["capacity"] = patch["capacity"]
    if not update:
        return slot
    return await slots.update_slot(db, business_id, slot_id, update)


async def delete_slot(db: AsyncDatabase, business_id, slot_id: str) -> None:
    """Delete is allowed only for an empty future slot; closing is the default
    removal action for anything with bookings."""
    slot = await slots.get_by_id(db, business_id, slot_id)
    if slot is None:
        raise not_found("Availability slot")
    if slot.get("booked_count", 0) > 0:
        raise AppError(
            "SLOT_NOT_EMPTY",
            "This slot has bookings — close it instead of deleting it.",
            http_status=409,
        )
    if ensure_utc(slot["start_at"]) <= utc_now():
        raise AppError("SLOT_NOT_FUTURE", "Only future slots can be deleted.", http_status=409)
    await slots.delete_slot(db, business_id, slot_id)


async def list_slots(db: AsyncDatabase, business_id, start: datetime, end: datetime) -> list[dict]:
    return await slots.list_range(db, business_id, start, end)


def _business_days(business: dict, start_day: date, count: int) -> list[date]:
    """Next N business days: days with configured working hours, or weekdays
    when no hours are configured."""
    configured = {day for day, hours in (business.get("working_hours") or {}).items() if hours}
    days: list[date] = []
    cursor = start_day
    while len(days) < count:
        name = WEEKDAYS[cursor.weekday()]
        if (configured and name in configured) or (not configured and cursor.weekday() < 5):
            days.append(cursor)
        cursor += timedelta(days=1)
    return days


async def availability_health(db: AsyncDatabase, business: dict, days_ahead: int = 7) -> dict:
    tz = business["timezone"]
    now = utc_now()
    today = today_local(tz)
    _, horizon_end = local_day_bounds(tz, today + timedelta(days=days_ahead))
    window = await slots.list_range(db, business["_id"], now, horizon_end)

    open_slots = [s for s in window if s.get("enabled") and s.get("booked_count", 0) < s.get("capacity", 1)]
    days_covered = {to_local(s["start_at"], tz).date() for s in open_slots}
    days_without = [
        (today + timedelta(days=offset)).isoformat()
        for offset in range(days_ahead)
        if (today + timedelta(days=offset)) not in days_covered
    ]
    next_business_days = _business_days(business, today, 3)
    covered_business_days = sum(1 for day in next_business_days if day in days_covered)

    return {
        "next_open": slot_view(open_slots[0], tz) if open_slots else None,
        "open_slots_7d": len(open_slots),
        "days_without_availability": days_without,
        "business_days_covered": covered_business_days,
        "business_days_total": len(next_business_days),
        "low_coverage": covered_business_days < len(next_business_days),
    }


def _repeating_plan(
    business: dict,
    weekdays: list[str],
    start_time: str,
    end_time: str,
    slot_minutes: int,
    capacity: int,
    weeks: int,
) -> list[dict]:
    """Enumerate candidate slots for a repeating schedule (pure, no DB)."""
    tz = business["timezone"]
    zone = business_tz(tz)
    open_t = _parse_local_time(start_time)
    close_t = _parse_local_time(end_time)
    if open_t is None or close_t is None:
        raise validation_error("INVALID_WINDOW", "Provide start/end times like 09:00.")
    if close_t <= open_t:
        raise validation_error("INVALID_WINDOW", "The end time must be after the start time.")

    candidates: list[dict] = []
    today = today_local(tz)
    for week in range(weeks):
        for weekday in sorted(set(weekdays), key=WEEKDAYS.index):
            day = today + timedelta(days=((WEEKDAYS.index(weekday) - today.weekday()) % 7) + week * 7)
            cursor = datetime.combine(day, open_t, tzinfo=zone)
            close_dt = datetime.combine(day, close_t, tzinfo=zone)
            while cursor + timedelta(minutes=slot_minutes) <= close_dt:
                end_dt = cursor + timedelta(minutes=slot_minutes)
                candidates.append(
                    {
                        "start_at": cursor.astimezone(timezone.utc),
                        "end_at": end_dt.astimezone(timezone.utc),
                        "capacity": capacity,
                    }
                )
                cursor = end_dt
    candidates.sort(key=lambda c: c["start_at"])
    return candidates


def _classify_candidates(candidates: list[dict], existing: list[dict], business: dict) -> dict:
    tz = business["timezone"]
    now = utc_now()
    exact = {(ensure_utc(s["start_at"]), ensure_utc(s["end_at"])) for s in existing}
    enabled = [s for s in existing if s.get("enabled")]

    plan: dict[str, list] = {"create": [], "skipped": [], "conflicts": []}
    for candidate in candidates:
        start_at, end_at = candidate["start_at"], candidate["end_at"]
        entry = {
            "start_at": start_at.isoformat(),
            "end_at": end_at.isoformat(),
            "local_date": to_local(start_at, tz).date().isoformat(),
            "label": local_label(start_at, end_at, tz),
            "capacity": candidate["capacity"],
        }
        if start_at <= now:
            plan["skipped"].append({**entry, "reason": "past"})
        elif (start_at, end_at) in exact:
            plan["skipped"].append({**entry, "reason": "exists"})
        elif any(ensure_utc(s["start_at"]) < end_at and ensure_utc(s["end_at"]) > start_at for s in enabled):
            plan["conflicts"].append({**entry, "reason": "overlap"})
        else:
            plan["create"].append(entry)
    return plan


async def _repeating_candidates(db: AsyncDatabase, business: dict, payload) -> tuple[list[dict], dict]:
    slot_minutes = payload.slot_minutes or (await _min_service_duration(db, business["_id"])) or 120
    candidates = _repeating_plan(
        business,
        payload.weekdays,
        payload.start_time,
        payload.end_time,
        slot_minutes,
        payload.capacity,
        payload.weeks,
    )
    start = min((c["start_at"] for c in candidates), default=utc_now())
    end = max((c["end_at"] for c in candidates), default=start)
    existing = await slots.list_range(db, business["_id"], start, end)
    return candidates, _classify_candidates(candidates, existing, business)


async def repeating_preview(db: AsyncDatabase, business: dict, payload) -> dict:
    _, plan = await _repeating_candidates(db, business, payload)
    return plan


async def repeating_create(db: AsyncDatabase, business: dict, payload) -> dict:
    """Idempotent bulk create — retrying never produces duplicates because
    creation goes through the unique (business, start, end) upsert."""
    candidates, plan = await _repeating_candidates(db, business, payload)
    wanted = {entry["start_at"]: entry for entry in plan["create"]}
    created = 0
    for candidate in candidates:
        if candidate["start_at"].isoformat() in wanted:
            await slots.upsert_slot(
                db, business["_id"], candidate["start_at"], candidate["end_at"], candidate["capacity"]
            )
            created += 1
    return {"created": created, "skipped": len(plan["skipped"]), "conflicts": len(plan["conflicts"])}


async def generate_slots(
    db: AsyncDatabase, business: dict, days: int, capacity: int = 1, duration_minutes: int = 120
) -> int:
    """Idempotent generation of slots across the business's next N days of working hours."""
    tz = business["timezone"]
    zone = business_tz(tz)
    created = 0
    today = today_local(tz)
    for offset in range(days):
        day = today + timedelta(days=offset)
        weekday = day.strftime("%a").lower()[:3]
        hours = (business.get("working_hours") or {}).get(weekday)
        if not hours:
            continue
        start_h, start_m = map(int, hours["open"].split(":"))
        end_h, end_m = map(int, hours["close"].split(":"))
        local_open = datetime(day.year, day.month, day.day, start_h, start_m, tzinfo=zone)
        local_close = datetime(day.year, day.month, day.day, end_h, end_m, tzinfo=zone)
        cursor = local_open
        while cursor + timedelta(minutes=duration_minutes) <= local_close:
            start_utc = cursor.astimezone(timezone.utc)
            end_utc = (cursor + timedelta(minutes=duration_minutes)).astimezone(timezone.utc)
            if start_utc > utc_now():
                await slots.upsert_slot(db, business["_id"], start_utc, end_utc, capacity)
                created += 1
            cursor += timedelta(minutes=duration_minutes)
    return created

"""Availability logic: service-area checks, slot queries, admin slot management."""

import re
from datetime import datetime, timedelta, timezone

from pymongo.asynchronous.database import AsyncDatabase

from app.core.errors import AppError, not_found, validation_error
from app.core.time import local_day_bounds, local_label, parse_local_date, today_local, utc_now
from app.repositories import services_repo, slots

ZIP_RE = re.compile(r"^\d{5}$")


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


def slot_view(slot: dict, timezone_name: str) -> dict:
    from app.core.time import ensure_utc

    return {
        "slot_id": str(slot["_id"]),
        "start_at": ensure_utc(slot["start_at"]).isoformat(),
        "end_at": ensure_utc(slot["end_at"]).isoformat(),
        "label": local_label(slot["start_at"], slot["end_at"], timezone_name),
        "remaining": slot["capacity"] - slot["booked_count"],
    }


async def create_slot(db: AsyncDatabase, business_id, start_at: datetime, end_at: datetime, capacity: int) -> dict:
    from app.core.time import ensure_utc

    start_at, end_at = ensure_utc(start_at), ensure_utc(end_at)
    if end_at <= start_at:
        raise validation_error("INVALID_WINDOW", "The slot end must be after the start.")
    if start_at <= utc_now():
        raise validation_error("PAST_SLOT", "Availability slots must start in the future.")
    slot = await slots.create_slot(db, business_id, start_at, end_at, capacity)
    if slot is None:
        raise AppError("SLOT_EXISTS", "A slot already exists for that exact window.", http_status=409)
    return slot


async def update_slot(db: AsyncDatabase, business_id, slot_id: str, patch: dict) -> dict:
    slot = await slots.get_by_id(db, business_id, slot_id)
    if slot is None:
        raise not_found("Availability slot")
    update: dict = {}
    if "enabled" in patch and patch["enabled"] is not None:
        # Never disable a slot below its booked count handling: disabling is allowed,
        # existing bookings are unaffected, but it cannot accept new bookings.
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


async def list_slots(db: AsyncDatabase, business_id, start: datetime, end: datetime) -> list[dict]:
    return await slots.list_range(db, business_id, start, end)


async def generate_slots(
    db: AsyncDatabase, business: dict, days: int, capacity: int = 1, duration_minutes: int = 120
) -> int:
    """Idempotent generation of slots across the business's next N days of working hours."""
    from app.core.time import business_tz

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

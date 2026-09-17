"""Dashboard aggregation per the overview metric definitions."""

from pymongo.asynchronous.database import AsyncDatabase

from app.core.time import local_day_bounds, today_local, utc_now
from app.repositories import appointments
from app.schemas.common import public_doc


async def summary(db: AsyncDatabase, business: dict, date_str: str | None = None) -> dict:
    tz = business["timezone"]
    from app.core.time import parse_local_date

    day = parse_local_date(date_str) if date_str else today_local(tz)
    if day is None:
        day = today_local(tz)
    start_utc, end_utc = local_day_bounds(tz, day)

    calls_today = await db.calls.count_documents(
        {"business_id": business["_id"], "started_at": {"$gte": start_utc, "$lt": end_utc}}
    )
    appointments_created = await db.appointments.count_documents(
        {"business_id": business["_id"], "status": "confirmed", "created_at": {"$gte": start_utc, "$lt": end_utc}}
    )
    customers_created = await db.customers.count_documents(
        {"business_id": business["_id"], "created_at": {"$gte": start_utc, "$lt": end_utc}}
    )
    outcome_cursor = db.calls.find(
        {"business_id": business["_id"], "started_at": {"$gte": start_utc, "$lt": end_utc}},
        {"outcome": 1},
    )
    outcome_docs = [doc async for doc in outcome_cursor]

    booked = sum(1 for d in outcome_docs if d.get("outcome") == "appointment_booked")
    eligible = sum(
        1
        for d in outcome_docs
        if d.get("outcome") in {"appointment_booked", "information_only", "unsupported_service_area", "no_available_slot", "caller_disconnected", "booking_failed", "safety_redirect"}
    )
    booking_rate = round(booked / eligible, 3) if eligible else 0.0

    upcoming = await appointments.upcoming(db, business["_id"], utc_now(), limit=5)
    return {
        "date": day.isoformat(),
        "timezone": tz,
        "calls_today": calls_today,
        "appointments_booked_today": appointments_created,
        "new_customers_today": customers_created,
        "booking_rate": booking_rate,
        "upcoming_appointments": [public_doc(a) for a in upcoming],
    }


async def activity(db: AsyncDatabase, business: dict, limit: int = 10) -> list[dict]:
    """Merged feed of the most recent calls and appointments."""
    recent_calls = [doc async for doc in db.calls.find({"business_id": business["_id"]}).sort("started_at", -1).limit(limit)]
    recent_appointments = [
        doc async for doc in db.appointments.find({"business_id": business["_id"]}).sort("created_at", -1).limit(limit)
    ]
    items = []
    for call in recent_calls:
        items.append(
            {
                "type": "call",
                "id": str(call["_id"]),
                "at": call.get("started_at") or call.get("created_at"),
                "label": f"Call {call.get('outcome', 'in progress').replace('_', ' ')}",
                "detail": call.get("caller_phone") or "Unknown caller",
            }
        )
    for appointment in recent_appointments:
        items.append(
            {
                "type": "appointment",
                "id": str(appointment["_id"]),
                "at": appointment.get("created_at"),
                "label": f"Appointment {appointment.get('status')}",
                "detail": appointment.get("service_slug", "").replace("_", " "),
            }
        )
    items.sort(key=lambda item: item["at"] or 0, reverse=True)
    for item in items:
        if item["at"]:
            item["at"] = item["at"].isoformat()
    return items[:limit]

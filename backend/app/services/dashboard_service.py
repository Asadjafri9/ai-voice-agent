"""Dashboard aggregation per the overview metric definitions.

Metric contract (repeated as help text in the UI):

- Calls answered: distinct inbound calls with a trusted `started_at` inside the
  business-local period. Queued calls that never started are not counted.
- Calls completed: calls with a trusted `ended_at` inside the period.
- Appointments booked: appointments created inside the period, regardless of
  their current status — a later completion or cancellation never rewrites
  history.
- Booking rate: calls started in the period with a linked appointment divided
  by ended calls started in the period. Calls still in progress are excluded.
- Completed visits: appointments whose transition to `completed` (recorded in
  `completed_at`) fell inside the period. Never inferred from `updated_at`.
- Upcoming visits: `confirmed` appointments with `start_at >= now`.
- Available openings: enabled future slots where `booked_count < capacity`.

All grouping happens against business-local day boundaries on the backend.
"""

from datetime import timedelta

from pymongo.asynchronous.database import AsyncDatabase

from app.core.time import ensure_utc, local_day_bounds, parse_local_date, today_local, utc_now
from app.repositories import appointments, integration_events
from app.schemas.common import public_doc
from app.services import availability_service
from app.services.appointment_service import appointment_view
from app.services.call_service import derive_outcome

OUTCOME_LABELS = {
    "appointment_booked": "Appointment booked",
    "information_only": "Information only",
    "unsupported_service_area": "Outside service area",
    "no_available_slot": "No open times",
    "caller_disconnected": "Caller hung up",
    "booking_failed": "Could not book",
    "safety_redirect": "Safety redirect",
    "unknown": "Processing",
}

ATTENTION_GRACE = timedelta(minutes=2)
STALE_EVENT_AGE = timedelta(minutes=10)


async def summary(db: AsyncDatabase, business: dict, date_str: str | None = None) -> dict:
    tz = business["timezone"]

    day = parse_local_date(date_str) if date_str else today_local(tz)
    if day is None:
        day = today_local(tz)
    start_utc, end_utc = local_day_bounds(tz, day)

    calls_today = await db.calls.count_documents(
        {"business_id": business["_id"], "started_at": {"$gte": start_utc, "$lt": end_utc}}
    )
    # "Booked today" means created today — a later status change never rewrites history.
    appointments_created = await db.appointments.count_documents(
        {"business_id": business["_id"], "created_at": {"$gte": start_utc, "$lt": end_utc}}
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


async def _window_counts(
    db: AsyncDatabase, business_id, tz: str, window_start_date, days: int
) -> dict:
    """Per-local-day metric buckets from two bounded queries (not per-day loops)."""
    from app.core.time import to_local

    window_start, _ = local_day_bounds(tz, window_start_date)
    _, window_end = local_day_bounds(tz, window_start_date + timedelta(days=days - 1))

    by_day: dict = {}
    for i in range(days):
        day = window_start_date + timedelta(days=i)
        by_day[day] = {"answered": 0, "ended": 0, "linked": 0, "booked": 0, "completed": 0}

    # Match the calls-list ordering key (started_at, falling back to created_at)
    # so headline counts reconcile exactly with the drill-down list.
    call_cursor = db.calls.find(
        {
            "business_id": business_id,
            "$expr": {
                "$and": [
                    {"$gte": [{"$ifNull": ["$started_at", "$created_at"]}, window_start]},
                    {"$lt": [{"$ifNull": ["$started_at", "$created_at"]}, window_end]},
                ]
            },
        },
        {"started_at": 1, "created_at": 1, "ended_at": 1, "appointment_id": 1},
    )
    async for doc in call_cursor:
        day = to_local(doc.get("started_at") or doc["created_at"], tz).date()
        bucket = by_day.get(day)
        if bucket is None:
            continue
        bucket["answered"] += 1
        if doc.get("ended_at"):
            bucket["ended"] += 1
            if doc.get("appointment_id"):
                bucket["linked"] += 1

    appt_cursor = db.appointments.find(
        {
            "business_id": business_id,
            "$or": [
                {"created_at": {"$gte": window_start, "$lt": window_end}},
                {"completed_at": {"$gte": window_start, "$lt": window_end}},
            ],
        },
        {"created_at": 1, "completed_at": 1},
    )
    async for doc in appt_cursor:
        created_at = doc.get("created_at")
        if created_at:
            created_day = to_local(created_at, tz).date()
            if created_day in by_day:
                by_day[created_day]["booked"] += 1
        completed_at = doc.get("completed_at")
        if completed_at:
            completed_day = to_local(completed_at, tz).date()
            if completed_day in by_day:
                by_day[completed_day]["completed"] += 1
    return by_day


def _totals(buckets: list[dict]) -> dict:
    answered = sum(b["answered"] for b in buckets)
    ended = sum(b["ended"] for b in buckets)
    linked = sum(b["linked"] for b in buckets)
    return {
        "calls_answered": answered,
        "calls_completed": ended,
        "appointments_booked": sum(b["booked"] for b in buckets),
        "booking_numerator": linked,
        "booking_denominator": ended,
        "booking_rate": round(linked / ended, 3) if ended else 0.0,
        "visits_completed": sum(b["completed"] for b in buckets),
    }


async def _recent_calls(db: AsyncDatabase, business_id, tz: str, limit: int = 6) -> list[dict]:
    pipeline = [
        {"$match": {"business_id": business_id}},
        {"$addFields": {"_sort": {"$ifNull": ["$started_at", "$created_at"]}}},
        {"$sort": {"_sort": -1, "_id": -1}},
        {"$limit": limit},
        {
            "$lookup": {
                "from": "customers",
                "localField": "customer_id",
                "foreignField": "_id",
                "as": "_customer",
            }
        },
        {"$addFields": {"_customer": {"$first": "$_customer"}}},
    ]
    rows: list[dict] = []
    now = utc_now()
    cursor = await db.calls.aggregate(pipeline)
    async for doc in cursor:
        customer = doc.get("_customer") or {}
        at = doc.get("started_at") or doc.get("created_at")
        final_pending = doc.get("ended_at") is None or doc.get("summary_status") == "pending"
        rows.append(
            {
                "id": str(doc["_id"]),
                "caller_name": customer.get("name"),
                "caller_phone": doc.get("caller_phone"),
                "at": ensure_utc(at).isoformat() if at else None,
                "outcome": doc.get("outcome") or "unknown",
                "outcome_label": OUTCOME_LABELS.get(doc.get("outcome") or "unknown", "Processing"),
                "duration_seconds": doc.get("duration_seconds"),
                "appointment_id": str(doc["appointment_id"]) if doc.get("appointment_id") else None,
                "processing": doc.get("ended_at") is None,
                "delayed": bool(
                    final_pending
                    and at is not None
                    and (now - ensure_utc(at)).total_seconds() > ATTENTION_GRACE.total_seconds()
                ),
            }
        )
    return rows


async def _attention_items(db: AsyncDatabase, business: dict, tz: str, health: dict) -> list[dict]:
    now = utc_now()
    items: list[dict] = []

    booking_failures = await db.calls.count_documents(
        {
            "business_id": business["_id"],
            "outcome": "booking_failed",
            "created_at": {"$gte": now - timedelta(hours=24)},
        }
    )
    if booking_failures:
        items.append(
            {
                "type": "booking_failures",
                "count": booking_failures,
                "message": f"{booking_failures} call{'s' if booking_failures != 1 else ''} could not finish a booking in the last 24 hours.",
                "href": "/dashboard/calls?outcome=booking_failed",
            }
        )

    grace_cutoff = now - ATTENTION_GRACE
    incomplete = await db.calls.count_documents(
        {
            "business_id": business["_id"],
            "created_at": {"$lt": grace_cutoff},
            "$or": [{"status": "ended"}, {"ended_at": {"$ne": None}}, {"ended_reason": {"$ne": None}}],
            "$and": [{"$or": [{"ended_at": None}, {"summary_status": "pending"}]}],
        }
    )
    if incomplete:
        items.append(
            {
                "type": "calls_incomplete",
                "count": incomplete,
                "message": f"{incomplete} finished call{'s are' if incomplete != 1 else ' is'} still processing.",
                "href": "/dashboard/calls?outcome=processing",
            }
        )

    stale_unknown = await db.calls.count_documents(
        {
            "business_id": business["_id"],
            "outcome": "unknown",
            "ended_at": {"$ne": None, "$lt": grace_cutoff},
        }
    )
    if stale_unknown:
        items.append(
            {
                "type": "calls_unknown_outcome",
                "count": stale_unknown,
                "message": f"{stale_unknown} ended call{'s have' if stale_unknown != 1 else ' has'} no outcome yet.",
                "href": "/dashboard/calls?outcome=unknown",
            }
        )

    stale_events = await integration_events.count_stale_unprocessed(
        db, "vapi", business["_id"], now - STALE_EVENT_AGE
    )
    if stale_events:
        items.append(
            {
                "type": "webhook_unprocessed",
                "count": stale_events,
                "message": f"{stale_events} call update{'s' if stale_events != 1 else ''} failed to save and may need a retry.",
                "href": "/dashboard/calls",
            }
        )

    if health["business_days_covered"] == 0:
        items.append(
            {
                "type": "no_availability",
                "count": 0,
                "message": "No open booking times in the next three business days.",
                "href": "/dashboard/availability",
            }
        )
    return items


OVERVIEW_PERIODS = {"today": 1, "7d": 7, "30d": 30}


async def overview(db: AsyncDatabase, business: dict, period: str = "7d", trend_days: int = 7) -> dict:
    """One consistent overview payload — replaces three independent requests.

    `period` selects the business-local window the headline metrics cover.
    Metrics and the trend share one bounded fetch per collection.
    """
    trend_days = min(max(trend_days, 1), 30)
    business_id = business["_id"]
    tz = business["timezone"]
    now = utc_now()
    today = today_local(tz)
    today_start, today_end = local_day_bounds(tz, today)

    period_days = OVERVIEW_PERIODS.get(period, OVERVIEW_PERIODS["7d"])
    period_start_date = today - timedelta(days=period_days - 1)

    window_days = max(period_days, trend_days)
    window_start_date = today - timedelta(days=window_days - 1)
    by_day = await _window_counts(db, business_id, tz, window_start_date, window_days)

    metrics = _totals(
        [by_day[today - timedelta(days=i)] for i in range(period_days - 1, -1, -1)]
    )

    trend: list[dict] = []
    for offset in range(trend_days - 1, -1, -1):
        day = today - timedelta(days=offset)
        bucket = by_day[day]
        ended = bucket["ended"]
        trend.append(
            {
                "date": day.isoformat(),
                "weekday": day.strftime("%a"),
                "calls_answered": bucket["answered"],
                "appointments_booked": bucket["booked"],
                "booking_rate": round(bucket["linked"] / ended, 3) if ended else 0.0,
            }
        )

    health = await availability_service.availability_health(db, business)

    schedule_docs = [
        doc
        async for doc in db.appointments.find(
            {"business_id": business_id, "start_at": {"$gte": today_start, "$lt": today_end}}
        ).sort("start_at", 1)
    ]
    customer_ids = {doc["customer_id"] for doc in schedule_docs if doc.get("customer_id")}
    customers_map = {}
    if customer_ids:
        async for customer in db.customers.find({"_id": {"$in": list(customer_ids)}}):
            customers_map[customer["_id"]] = customer
    today_schedule = [
        appointment_view(doc, tz, customers_map.get(doc.get("customer_id"))) for doc in schedule_docs
    ]

    next_upcoming: list[dict] = []
    if not today_schedule:
        upcoming_docs = await appointments.upcoming(db, business_id, now, limit=3)
        if upcoming_docs:
            upcoming_customers = {}
            async for customer in db.customers.find(
                {"_id": {"$in": [d["customer_id"] for d in upcoming_docs if d.get("customer_id")]}}
            ):
                upcoming_customers[customer["_id"]] = customer
            next_upcoming = [
                appointment_view(doc, tz, upcoming_customers.get(doc.get("customer_id")))
                for doc in upcoming_docs
            ]

    return {
        "meta": {
            "timezone": tz,
            "local_date": today.isoformat(),
            "generated_at": now.isoformat(),
            "trend_days": trend_days,
            "period": period if period in OVERVIEW_PERIODS else "7d",
            "period_from": period_start_date.isoformat(),
            "period_to": today.isoformat(),
        },
        "metrics": metrics,
        "trend": trend,
        "attention": await _attention_items(db, business, tz, health),
        "schedule": {"today": today_schedule, "next": next_upcoming},
        "recent_calls": await _recent_calls(db, business_id, tz),
        "availability_health": health,
    }


async def activity(db: AsyncDatabase, business: dict, limit: int = 10) -> list[dict]:
    """Merged feed of the most recent calls and appointments (legacy endpoint)."""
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

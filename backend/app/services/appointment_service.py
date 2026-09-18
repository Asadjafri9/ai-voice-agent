"""Appointment list/detail projections.

The dashboard consumes a purpose-built DTO — never raw documents — so every row
carries customer, phone, service, issue, address, source label, and the
transition timestamp relevant to its status. All grouping uses business-local
dates computed on the backend.
"""

import base64
import json
import re
from datetime import datetime, timedelta

from bson import ObjectId
from pymongo.asynchronous.database import AsyncDatabase

from app.core.errors import validation_error
from app.core.time import ensure_utc, local_day_bounds, local_label, parse_instant, today_local, utc_now
from app.repositories import appointments

SOURCE_LABELS = {
    "ai_phone": "AI receptionist",
    "manual": "Manual",
}

SCOPES = {"today", "upcoming", "past", "cancelled", "all"}

_STATUS_TS = {
    "confirmed": "confirmed_at",
    "completed": "completed_at",
    "cancelled": "cancelled_at",
    "no_show": "no_show_at",
}


def appointment_view(doc: dict, timezone_name: str, customer: dict | None = None) -> dict:
    """Purpose-built list DTO for the appointments UI."""
    customer = customer if customer is not None else doc.get("_customer") or {}
    status = doc.get("status")
    status_ts = doc.get(_STATUS_TS.get(status, ""))
    service = doc.get("_service") or {}
    return {
        "id": str(doc["_id"]),
        "status": status,
        "status_at": ensure_utc(status_ts).isoformat() if status_ts else None,
        "start_at": ensure_utc(doc["start_at"]).isoformat(),
        "end_at": ensure_utc(doc["end_at"]).isoformat(),
        "local_date": _local_date(doc["start_at"], timezone_name),
        "label": local_label(doc["start_at"], doc["end_at"], timezone_name),
        "service_slug": doc.get("service_slug"),
        "service_name": service.get("name"),
        "issue": doc.get("issue"),
        "customer_id": str(doc["customer_id"]) if doc.get("customer_id") else None,
        "customer_name": customer.get("name"),
        "customer_phone": customer.get("phone"),
        "service_address": doc.get("service_address"),
        "source": doc.get("source"),
        "source_label": SOURCE_LABELS.get(doc.get("source"), "Manual"),
        "vapi_call_id": doc.get("vapi_call_id"),
        "slot_id": str(doc["slot_id"]) if doc.get("slot_id") else None,
        "created_at": ensure_utc(doc["created_at"]).isoformat() if doc.get("created_at") else None,
    }


def _local_date(value: datetime, timezone_name: str) -> str:
    from app.core.time import to_local

    return to_local(value, timezone_name).date().isoformat()


def _scope_query(scope: str, timezone_name: str, business_id) -> tuple[dict, int]:
    """Return (base match, sort direction on start_at) for a tab scope."""
    tz = timezone_name
    today = today_local(tz)
    today_start, today_end = local_day_bounds(tz, today)
    now = utc_now()
    base = {"business_id": business_id}
    if scope == "today":
        base["start_at"] = {"$gte": today_start, "$lt": today_end}
        return base, 1
    if scope == "upcoming":
        base["status"] = "confirmed"
        base["start_at"] = {"$gte": now}
        return base, 1
    if scope == "past":
        base["start_at"] = {"$lt": now}
        return base, -1
    if scope == "cancelled":
        base["status"] = "cancelled"
        return base, -1
    return base, -1  # all


def _encode_cursor(key: datetime, doc_id, direction: int) -> str:
    payload = {"k": ensure_utc(key).isoformat(), "id": str(doc_id), "d": direction}
    return base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()


def _decode_cursor(cursor: str | None):
    if not cursor:
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(cursor.encode()).decode())
        return parse_instant(data["k"]), ObjectId(data["id"]), int(data.get("d", -1))
    except Exception:
        return None


async def list_scoped(
    db: AsyncDatabase,
    business: dict,
    scope: str,
    cursor: str | None = None,
    limit: int = 50,
    search: str | None = None,
    status: str | None = None,
    service: str | None = None,
    from_: datetime | None = None,
    to: datetime | None = None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
) -> dict:
    """Tab-scoped, customer-joined appointment listing sorted by schedule time."""
    if scope not in SCOPES:
        raise validation_error("INVALID_SCOPE", f"scope must be one of {sorted(SCOPES)}")

    business_id = business["_id"]
    tz = business["timezone"]
    match, direction = _scope_query(scope, tz, business_id)

    if status and scope in {"all", "past", "today"}:
        match["status"] = status
    if service:
        match["service_slug"] = service
    if from_ or to:
        window = dict(match.get("start_at") or {})
        if from_:
            window["$gte"] = ensure_utc(from_)
        if to:
            window["$lt"] = ensure_utc(to)
        match["start_at"] = window
    if created_from or created_to:
        booked_window = dict(match.get("created_at") or {})
        if created_from:
            booked_window["$gte"] = ensure_utc(created_from)
        if created_to:
            booked_window["$lt"] = ensure_utc(created_to)
        match["created_at"] = booked_window

    pipeline: list[dict] = [
        {"$match": match},
        {
            "$lookup": {
                "from": "customers",
                "localField": "customer_id",
                "foreignField": "_id",
                "as": "_customer",
            }
        },
        {"$addFields": {"_customer": {"$first": "$_customer"}}},
        {
            "$lookup": {
                "from": "services",
                "localField": "service_id",
                "foreignField": "_id",
                "as": "_service",
            }
        },
        {"$addFields": {"_service": {"$first": "$_service"}}},
    ]
    if search:
        clauses = [{"_customer.name": {"$regex": re.escape(search), "$options": "i"}}]
        digits = re.sub(r"\D", "", search)
        if digits:
            # Match phone numbers regardless of formatting/punctuation.
            clauses.append({"_customer.phone": {"$regex": r"\D*".join(map(re.escape, digits))}})
        else:
            clauses.append({"_customer.phone": {"$regex": re.escape(search)}})
        pipeline.append({"$match": {"$or": clauses}})

    decoded = _decode_cursor(cursor)
    if decoded:
        key, last_id, _ = decoded
        comparator = "$gt" if direction == 1 else "$lt"
        pipeline.append(
            {
                "$match": {
                    "$or": [
                        {"start_at": {comparator: key}},
                        {"start_at": key, "_id": {comparator: last_id}},
                    ]
                }
            }
        )

    pipeline += [{"$sort": {"start_at": direction, "_id": direction}}, {"$limit": limit + 1}]
    cursor = await db.appointments.aggregate(pipeline)
    docs = [doc async for doc in cursor]

    next_cursor = None
    if len(docs) > limit:
        last = docs[limit - 1]
        next_cursor = _encode_cursor(last["start_at"], last["_id"], direction)
    return {
        "appointments": [appointment_view(doc, tz) for doc in docs[:limit]],
        "next_cursor": next_cursor,
    }


async def scope_counts(db: AsyncDatabase, business: dict) -> dict:
    tz = business["timezone"]
    counts: dict[str, int] = {}
    for scope in ("today", "upcoming", "past", "cancelled", "all"):
        match, _ = _scope_query(scope, tz, business["_id"])
        counts[scope] = await db.appointments.count_documents(match)
    return counts

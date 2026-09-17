"""Index definitions. Applied by the seed command and safe to run repeatedly."""

from __future__ import annotations

from pymongo.asynchronous.database import AsyncDatabase


async def ensure_indexes(db: AsyncDatabase) -> None:
    await db.admin_users.create_index("email", unique=True)

    await db.sessions.create_index("token_hash", unique=True)
    await db.sessions.create_index("expires_at", expireAfterSeconds=0)

    await db.services.create_index(
        [("business_id", 1), ("slug", 1)], unique=True, name="business_slug_unique"
    )

    await db.availability_slots.create_index(
        [("business_id", 1), ("start_at", 1), ("end_at", 1)],
        unique=True,
        name="business_slot_unique",
    )
    await db.availability_slots.create_index(
        [("business_id", 1), ("start_at", 1), ("enabled", 1)],
        name="business_start_enabled",
    )

    await db.customers.create_index(
        [("business_id", 1), ("phone", 1)],
        unique=True,
        partialFilterExpression={"phone": {"$type": "string"}},
        name="business_phone_unique",
    )

    await db.appointments.create_index(
        [("business_id", 1), ("vapi_call_id", 1)],
        unique=True,
        partialFilterExpression={"vapi_call_id": {"$type": "string"}},
        name="business_call_unique",
    )
    await db.appointments.create_index(
        [("business_id", 1), ("start_at", 1), ("status", 1)],
        name="business_start_status",
    )
    await db.appointments.create_index(
        [("business_id", 1), ("status", 1), ("start_at", 1)],
        name="business_status_start",
    )
    await db.appointments.create_index(
        [("business_id", 1), ("created_at", -1)],
        name="business_created",
    )
    await db.appointments.create_index(
        [("business_id", 1), ("customer_id", 1), ("created_at", -1)],
        name="business_customer_created",
    )

    await db.calls.create_index(
        [("business_id", 1), ("vapi_call_id", 1)], unique=True, name="business_vapi_call_unique"
    )
    await db.calls.create_index(
        [("business_id", 1), ("started_at", -1)], name="business_started"
    )
    await db.calls.create_index(
        [("business_id", 1), ("created_at", -1)], name="business_call_created"
    )
    await db.calls.create_index(
        [("business_id", 1), ("outcome", 1)], name="business_outcome"
    )

    await db.integration_events.create_index("fingerprint", unique=True, name="fingerprint_unique")
    await db.integration_events.create_index("expires_at", expireAfterSeconds=0, name="events_ttl")
    await db.integration_events.create_index(
        [("business_id", 1), ("processed", 1), ("received_at", -1)],
        name="business_unprocessed",
    )

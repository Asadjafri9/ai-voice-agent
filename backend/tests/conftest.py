import asyncio
import os
import sys
from pathlib import Path

import pytest

backend_root = Path(__file__).resolve().parents[1]
if str(backend_root) not in sys.path:
    sys.path.insert(0, str(backend_root))

# Point the app at a dedicated test database before settings are first read.
os.environ["MONGODB_DATABASE"] = "ai_voice_agent_test"
os.environ.setdefault("APP_ENV", "test")

TEST_DB_NAME = "ai_voice_agent_test"

COLLECTIONS = (
    "businesses",
    "services",
    "availability_slots",
    "customers",
    "appointments",
    "calls",
    "admin_users",
    "sessions",
    "integration_events",
)


_LOOP = asyncio.new_event_loop()


def run(coro):
    # AsyncMongoClient binds to the first loop it runs on, so all helpers share one loop.
    return _LOOP.run_until_complete(coro)


def mongo_available() -> bool:
    from app.core.config import get_settings

    return bool(get_settings().mongodb_uri)


requires_mongo = pytest.mark.skipif(not mongo_available(), reason="MONGODB_URI not configured")


async def fresh_db():
    """Clean test database + shared client for transaction-aware services."""
    from pymongo import AsyncMongoClient

    from app.core.config import get_settings
    from app.db.client import override_client
    from app.db.indexes import ensure_indexes

    client = AsyncMongoClient(get_settings().mongodb_uri, serverSelectionTimeoutMS=8000)
    db = client[TEST_DB_NAME]
    await ensure_indexes(db)
    for name in COLLECTIONS:
        await db[name].delete_many({})
    override_client(client)
    return client, db


async def seed_business(db, **overrides):
    from app.core.time import utc_now

    doc = {
        "name": "CoolAir Heating & Cooling",
        "slug": "coolair",
        "timezone": "America/Chicago",
        "phone": "+12145550100",
        "address": {"city": "Dallas", "state": "TX"},
        "working_hours": {
            "mon": {"open": "08:00", "close": "18:00"},
            "sat": {"open": "09:00", "close": "15:00"},
            "sun": None,
        },
        "service_zip_codes": ["75201", "75202"],
        "ai_settings": {"assistant_name": "Emily", "transcript_retention_days": 30},
        "voice": {"vapi_assistant_id": "asst_test", "vapi_phone_number_id": "pn_test", "sync_status": "synced"},
        "faq": [],
        "active": True,
        "created_at": utc_now(),
        "updated_at": utc_now(),
    }
    doc.update(overrides)
    result = await db.businesses.insert_one(doc)
    return await db.businesses.find_one({"_id": result.inserted_id})


async def seed_service(db, business_id, slug="ac_repair", **overrides):
    from app.core.time import utc_now

    doc = {
        "business_id": business_id,
        "name": "AC Repair",
        "slug": slug,
        "description": "Residential AC repair",
        "duration_minutes": 120,
        "active": True,
        "created_at": utc_now(),
        "updated_at": utc_now(),
    }
    doc.update(overrides)
    result = await db.services.insert_one(doc)
    return await db.services.find_one({"_id": result.inserted_id})


async def seed_slot(db, business_id, hours_ahead=48, capacity=1, enabled=True):
    from datetime import timedelta

    from app.core.time import utc_now

    start = utc_now() + timedelta(hours=hours_ahead)
    doc = {
        "business_id": business_id,
        "start_at": start,
        "end_at": start + timedelta(hours=2),
        "capacity": capacity,
        "booked_count": 0,
        "enabled": enabled,
        "created_at": utc_now(),
    }
    result = await db.availability_slots.insert_one(doc)
    return await db.availability_slots.find_one({"_id": result.inserted_id})


def booking_args(slot_id, **overrides):
    args = {
        "customer_name": "John Smith",
        "phone": "+12145551234",
        "street_address": "123 Main Street",
        "city": "Dallas",
        "state": "TX",
        "zip_code": "75201",
        "service_slug": "ac_repair",
        "issue": "AC blowing warm air",
        "slot_id": str(slot_id),
        "customer_confirmed": True,
    }
    args.update(overrides)
    return args


def sign_body(body: bytes, secret: str, timestamp: str) -> str:
    import hashlib
    import hmac

    return hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()

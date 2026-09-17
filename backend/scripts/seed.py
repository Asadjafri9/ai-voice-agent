"""Idempotent seed for the CoolAir demo business, services, slots, and admin.

Safe to run repeatedly: every write is an upsert keyed on natural unique fields
and never touches records created by live calls.
"""

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.auth.passwords import hash_password
from app.core.config import get_settings
from app.core.time import utc_now
from app.db.client import close, connect, get_database
from app.db.indexes import ensure_indexes
from app.services.availability_service import generate_slots

BUSINESS = {
    "name": "CoolAir Heating & Cooling",
    "slug": "coolair",
    "timezone": "America/Chicago",
    "phone": "+12145550100",
    "address": {"city": "Dallas", "state": "TX"},
    "working_hours": {
        "mon": {"open": "08:00", "close": "18:00"},
        "tue": {"open": "08:00", "close": "18:00"},
        "wed": {"open": "08:00", "close": "18:00"},
        "thu": {"open": "08:00", "close": "18:00"},
        "fri": {"open": "08:00", "close": "18:00"},
        "sat": {"open": "09:00", "close": "15:00"},
        "sun": None,
    },
    "service_zip_codes": ["75201", "75202", "75203", "75204", "75001", "75006"],
    "ai_settings": {
        "assistant_name": "Emily",
        "greeting": "Thanks for calling CoolAir Heating & Cooling. I'm Emily, the AI receptionist. This call may be transcribed for scheduling and quality. How can I help you today?",
        "transcript_retention_days": 30,
    },
    "voice": {"vapi_assistant_id": None, "vapi_phone_number_id": None, "sync_status": "not_configured"},
    "faq": [
        "CoolAir serves residential customers in the Dallas area.",
        "Appointments are scheduled in two-hour windows during business hours.",
        "CoolAir does not provide pricing over the phone; estimates are given on site.",
        "For emergencies such as gas smells or fire, callers should contact 911 or their utility emergency line.",
    ],
    "active": True,
}

SERVICES = [
    {"name": "AC Repair", "slug": "ac_repair", "description": "Residential air conditioning repair", "duration_minutes": 120, "active": True},
    {"name": "Heating Repair", "slug": "heating_repair", "description": "Residential heating and furnace repair", "duration_minutes": 120, "active": True},
    {"name": "HVAC Maintenance", "slug": "hvac_maintenance", "description": "Seasonal tune-up and maintenance visit", "duration_minutes": 120, "active": True},
    {"name": "Replacement Estimate", "slug": "replacement_estimate", "description": "In-home estimate for system replacement or installation", "duration_minutes": 120, "active": True},
]


async def seed() -> None:
    settings = get_settings()
    await connect()
    db = get_database()
    await ensure_indexes(db)

    now = utc_now()
    business = await db.businesses.find_one({"slug": BUSINESS["slug"]})
    if business:
        update = {k: v for k, v in BUSINESS.items() if k != "voice"}
        update["updated_at"] = now
        # Preserve live Vapi voice IDs if a sync already ran.
        await db.businesses.update_one({"_id": business["_id"]}, {"$set": update})
        business = await db.businesses.find_one({"_id": business["_id"]})
    else:
        doc = {**BUSINESS, "created_at": now, "updated_at": now}
        result = await db.businesses.insert_one(doc)
        business = await db.businesses.find_one({"_id": result.inserted_id})
    print(f"business: {business['name']} ({business['_id']})")

    for service in SERVICES:
        await db.services.update_one(
            {"business_id": business["_id"], "slug": service["slug"]},
            {"$set": {**service, "updated_at": now}, "$setOnInsert": {"business_id": business["_id"], "created_at": now}},
            upsert=True,
        )
    print(f"services: {len(SERVICES)}")

    slot_count = await generate_slots(db, business, days=14, capacity=1, duration_minutes=120)
    print(f"slots generated/verified: {slot_count}")

    email = settings.demo_admin_email.lower()
    await db.admin_users.update_one(
        {"email": email},
        {
            "$set": {"email": email, "business_id": business["_id"], "role": "admin", "active": True, "updated_at": now},
            "$setOnInsert": {"password_hash": hash_password(settings.demo_admin_password), "created_at": now},
        },
        upsert=True,
    )
    print(f"admin: {email}")

    await close()
    print("seed complete")


if __name__ == "__main__":
    asyncio.run(seed())

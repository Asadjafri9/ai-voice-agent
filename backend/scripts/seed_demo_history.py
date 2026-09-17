"""Seed ~30 days of demo history: customers, calls, and appointments.

Run: MONGODB_URI_OVERRIDE=<uri> .venv/bin/python scripts/seed_demo_history.py

Inserts documents with the same shapes the live pipeline writes so every
dashboard surface (overview trend, calls list, appointments tabs, customers)
has realistic records. Past appointments get matching availability_slots docs
so week navigation stays consistent; upcoming bookings reuse real open slots.
"""

import asyncio
import os
import random
import sys
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from bson import ObjectId
from pymongo import AsyncMongoClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.core.config import get_settings  # noqa: E402

TZ = ZoneInfo("America/Chicago")
NOW = datetime.now(timezone.utc)

ISSUES = {
    "ac_repair": [
        "A/C is blowing warm air",
        "AC unit won't turn on",
        "Weak airflow from the vents",
        "AC is leaking water inside",
    ],
    "heating_repair": [
        "Furnace is making a loud banging noise",
        "No heat coming from the vents",
        "Heater keeps short-cycling",
    ],
    "hvac_maintenance": [
        "Seasonal HVAC tune-up",
        "Annual maintenance and filter change",
    ],
    "replacement_estimate": [
        "Wants a quote to replace a 15-year-old AC unit",
        "Estimate for a full system replacement",
    ],
}

CUSTOMERS = [
    {"name": "Maria Gonzalez", "phone": "+12145550217", "street": "2210 Cedar Springs Rd", "zip": "75201"},
    {"name": "James Patterson", "phone": "+14695550133", "street": "4820 Live Oak St", "zip": "75204"},
    {"name": "Linda Chen", "phone": "+12145550988", "street": "915 Elm Street Apt 4B", "zip": "75202"},
    {"name": "Robert Delgado", "phone": "+19725550164", "street": "1330 Belt Line Rd", "zip": "75006"},
    {"name": "Susan Okafor", "phone": "+12145550771", "street": "77 Ross Ave", "zip": "75201"},
    {"name": "Michael Tran", "phone": "+14695550290", "street": "3100 Commerce St", "zip": "75203"},
    {"name": "Karen Whitfield", "phone": "+12145550345", "street": "560 Swiss Ave", "zip": "75204"},
    {"name": "Jose Ramirez", "phone": "+19725550812", "street": "88 Keller Springs Rd", "zip": "75001"},
]

NON_BOOKED_OUTCOMES = [
    ("information_only", "Asked about weekend hours and service area coverage.", "caller-ended-call"),
    ("information_only", "Wanted to know if the company services heat pumps.", "customer-ended-call"),
    ("information_only", "Asked whether maintenance visits include filter replacement.", "assistant-ended-call"),
    ("caller_disconnected", "Caller hung up during the greeting.", "customer-ended-call"),
    ("caller_disconnected", "Line dropped while collecting the service address.", "customer-silence-timed-out"),
    ("unsupported_service_area", "Caller in Fort Worth — outside the service area.", "assistant-ended-call"),
    ("unsupported_service_area", "Caller ZIP 76102 is not covered.", "assistant-ended-call"),
    ("no_available_slot", "Wanted same-day service; no openings remained today.", "customer-ended-call"),
    ("no_available_slot", "Requested Saturday afternoon; the only window was already full.", "assistant-ended-call"),
    ("safety_redirect", "Caller reported a gas smell — redirected to call 911 and the utility emergency line. No appointment created.", "assistant-ended-call"),
]


def _call_doc(business_id, customer, start_utc, outcome, intent, summary, appointment_id=None, call_type="inboundPhoneCall"):
    duration = random.randint(90, 420) if outcome == "appointment_booked" else random.randint(35, 180)
    end_utc = start_utc + timedelta(seconds=duration)
    requested = outcome in ("appointment_booked", "no_available_slot")
    return {
        "_id": ObjectId(),
        "business_id": business_id,
        "vapi_call_id": f"seed-{uuid.uuid4()}",
        "call_type": call_type,
        "caller_phone": customer["phone"] if customer else None,
        "customer_id": customer["_id"] if customer else None,
        "status": "ended",
        "outcome": outcome,
        "intent": intent,
        "summary": summary,
        "summary_status": "ready",
        "structured_output": {
            "caller_name": customer["name"] if customer else None,
            "primary_intent": intent,
            "requested_booking": requested,
            "service_zip": (customer or {}).get("zip"),
            "issue": summary if requested else None,
            "summary": summary,
        },
        "context": {"booked": outcome == "appointment_booked", "requested_booking": requested},
        "appointment_id": appointment_id,
        "started_at": start_utc,
        "ended_at": end_utc,
        "duration_seconds": duration,
        "ended_reason": "assistant-ended-call",
        "transcript": f"AI: Thanks for calling CoolAir Heating & Cooling, this is Emily.\nCaller: Hi, {summary.split('.')[0].lower()}.\nAI: I'd be happy to help with that.",
        "messages": [],
        "transcript_expires_at": end_utc + timedelta(days=30),
        "created_at": start_utc,
        "updated_at": end_utc,
    }


def _working_start(days_ago, hour, minute=0):
    d = (NOW - timedelta(days=days_ago)).astimezone(TZ)
    return d.replace(hour=hour, minute=minute, second=0, microsecond=0).astimezone(timezone.utc)


async def main():
    uri = os.environ.get("MONGODB_URI_OVERRIDE") or get_settings().mongodb_uri
    client = AsyncMongoClient(uri)
    db = client[uri.split("/")[-1].split("?")[0] or "ai_voice_agent"]
    if "ai_dentist" in str(db.name):
        db = client["ai_voice_agent"]

    business = await db.businesses.find_one({})
    business_id = business["_id"]
    services = {s["slug"]: s async for s in db.services.find({"active": True})}
    print(f"business: {business.get('name')}  services: {list(services)}")

    # --- customers -----------------------------------------------------------
    customer_docs = {}
    existing = await db.customers.find_one({"business_id": business_id, "phone": "+12145550142"})
    if existing:
        customer_docs["+12145550142"] = existing
    for c in CUSTOMERS:
        created = NOW - timedelta(days=random.randint(3, 28))
        doc = {
            "_id": ObjectId(),
            "business_id": business_id,
            "phone": c["phone"],
            "name": c["name"],
            "address": {"street": c["street"], "city": "Dallas", "state": "TX", "zip_code": c["zip"]},
            "created_at": created,
            "updated_at": created,
        }
        await db.customers.update_one(
            {"business_id": business_id, "phone": c["phone"]}, {"$setOnInsert": doc}, upsert=True
        )
        customer_docs[c["phone"]] = await db.customers.find_one({"business_id": business_id, "phone": c["phone"]})
    customers = list(customer_docs.values())
    print(f"customers: {len(customers)}")

    # --- booked calls + appointments -----------------------------------------
    # (days_ago, hour_local, service, status) — 11 past, 3 upcoming
    bookings = [
        (28, 9, "ac_repair", "completed"),
        (26, 14, "hvac_maintenance", "completed"),
        (22, 10, "heating_repair", "completed"),
        (19, 11, "ac_repair", "cancelled"),
        (16, 15, "replacement_estimate", "completed"),
        (13, 9, "hvac_maintenance", "completed"),
        (11, 13, "ac_repair", "no_show"),
        (9, 10, "heating_repair", "completed"),
        (7, 14, "ac_repair", "completed"),
        (5, 9, "hvac_maintenance", "completed"),
        (3, 11, "ac_repair", "cancelled"),
    ]
    calls, appointments, slots = [], [], []
    customer_cycle = customers * 2  # reuse customers for repeat bookings

    for i, (days_ago, hour, slug, appt_status) in enumerate(bookings):
        customer = customer_cycle[i % len(customer_cycle)]
        start_utc = _working_start(days_ago, hour)
        end_utc = start_utc + timedelta(minutes=services[slug]["duration_minutes"])
        booked_at = start_utc - timedelta(days=random.randint(1, 3), hours=random.randint(0, 5))
        issue = random.choice(ISSUES[slug])
        appt_id, slot_id = ObjectId(), ObjectId()

        history = [{"status": "confirmed", "at": booked_at, "actor": "ai_receptionist"}]
        appt = {
            "_id": appt_id,
            "business_id": business_id,
            "customer_id": customer["_id"],
            "service_id": services[slug]["_id"],
            "service_slug": slug,
            "slot_id": slot_id,
            "start_at": start_utc,
            "end_at": end_utc,
            "service_address": customer["address"],
            "issue": issue,
            "status": appt_status,
            "status_history": history,
            "confirmed_at": booked_at,
            "source": "ai_phone",
            "vapi_call_id": None,  # filled below
            "created_at": booked_at,
            "updated_at": booked_at,
        }
        if appt_status == "completed":
            appt["completed_at"] = end_utc
            history.append({"status": "completed", "at": end_utc, "actor": "admin"})
        elif appt_status == "cancelled":
            cancelled_at = start_utc - timedelta(hours=20)
            appt["cancelled_at"] = cancelled_at
            history.append({"status": "cancelled", "at": cancelled_at, "actor": "admin"})
        elif appt_status == "no_show":
            appt["no_show_at"] = end_utc
            history.append({"status": "no_show", "at": end_utc, "actor": "admin"})
        appt["updated_at"] = history[-1]["at"]

        summary = f"{customer['name']} booked {services[slug]['name']} — {issue.lower()}."
        call = _call_doc(business_id, customer, booked_at, "appointment_booked", slug, summary, appointment_id=appt_id)
        appt["vapi_call_id"] = call["vapi_call_id"]

        slots.append({
            "_id": slot_id,
            "business_id": business_id,
            "start_at": start_utc,
            "end_at": end_utc,
            "capacity": 1,
            "booked_count": 0 if appt_status == "cancelled" else 1,
            "enabled": True,
            "created_at": booked_at,
        })
        calls.append(call)
        appointments.append(appt)

    # Upcoming confirmed bookings reuse real open slots so availability reflects them.
    open_slots = [
        s
        async for s in db.availability_slots.find(
            {"business_id": business_id, "enabled": True, "booked_count": {"$lt": 1},
             "start_at": {"$gt": NOW}}
        ).sort("start_at", 1).limit(3)
    ]
    for i, slot in enumerate(open_slots):
        customer = customers[(i + 3) % len(customers)]
        slug = random.choice(list(services))
        booked_at = NOW - timedelta(hours=random.randint(6, 48))
        appt_id = ObjectId()
        issue = random.choice(ISSUES[slug])
        appt = {
            "_id": appt_id,
            "business_id": business_id,
            "customer_id": customer["_id"],
            "service_id": services[slug]["_id"],
            "service_slug": slug,
            "slot_id": slot["_id"],
            "start_at": slot["start_at"],
            "end_at": slot["end_at"],
            "service_address": customer["address"],
            "issue": issue,
            "status": "confirmed",
            "status_history": [{"status": "confirmed", "at": booked_at, "actor": "ai_receptionist"}],
            "confirmed_at": booked_at,
            "source": "ai_phone",
            "created_at": booked_at,
            "updated_at": booked_at,
        }
        summary = f"{customer['name']} booked {services[slug]['name']} — {issue.lower()}."
        call = _call_doc(business_id, customer, booked_at, "appointment_booked", slug, summary, appointment_id=appt_id)
        appt["vapi_call_id"] = call["vapi_call_id"]
        calls.append(call)
        appointments.append(appt)
        await db.availability_slots.update_one(
            {"_id": slot["_id"]}, {"$inc": {"booked_count": 1}, "$set": {"updated_at": booked_at}}
        )

    # --- non-booked calls -----------------------------------------------------
    for i, (outcome, summary, reason) in enumerate(NON_BOOKED_OUTCOMES):
        days_ago = [27, 24, 20, 17, 14, 12, 8, 6, 2, 1][i]
        hour = random.choice([9, 10, 11, 13, 14, 16])
        customer = customers[i % len(customers)] if outcome != "safety_redirect" else None
        start_utc = _working_start(days_ago, hour, random.choice([0, 15, 30, 45]))
        intent = random.choice(list(services)) if outcome not in ("information_only", "safety_redirect") else None
        call = _call_doc(business_id, customer, start_utc, outcome, intent, summary)
        call["ended_reason"] = reason
        calls.append(call)

    if calls:
        await db.calls.insert_many(calls)
    if appointments:
        await db.appointments.insert_many(appointments)
    if slots:
        await db.availability_slots.insert_many(slots)

    print(f"inserted: {len(calls)} calls, {len(appointments)} appointments, {len(slots)} past slots")
    print(f"booked into {len(open_slots)} existing open slots")


if __name__ == "__main__":
    asyncio.run(main())

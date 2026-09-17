"""Admin-only development reset: removes demo calls/customers/appointments and
restores slot counts. NEVER exposed as an HTTP endpoint. Run locally only:

    python scripts/reset_demo.py --confirm
"""

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.config import get_settings
from app.db.client import close, connect, get_database


async def reset() -> None:
    await connect()
    db = get_database()
    business = await db.businesses.find_one({"slug": "coolair"})
    if not business:
        print("No seeded business found; nothing to reset.")
        await close()
        return
    bid = business["_id"]

    deleted_appointments = (await db.appointments.delete_many({"business_id": bid})).deleted_count
    deleted_calls = (await db.calls.delete_many({"business_id": bid})).deleted_count
    deleted_customers = (await db.customers.delete_many({"business_id": bid})).deleted_count
    deleted_events = (await db.integration_events.delete_many({"business_id": bid})).deleted_count
    await db.availability_slots.update_many({"business_id": bid}, {"$set": {"booked_count": 0, "enabled": True}})

    print(
        f"reset complete: {deleted_appointments} appointments, {deleted_calls} calls, "
        f"{deleted_customers} customers, {deleted_events} events removed; slot counts restored"
    )
    await close()


if __name__ == "__main__":
    if "--confirm" not in sys.argv:
        print("Refusing to run without --confirm. This deletes demo call/customer/appointment data.")
        sys.exit(1)
    asyncio.run(reset())

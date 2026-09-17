from datetime import datetime

from bson import ObjectId
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.core.time import utc_now


async def get_by_id(db: AsyncDatabase, business_id, slot_id) -> dict | None:
    try:
        return await db.availability_slots.find_one(
            {"_id": ObjectId(slot_id), "business_id": business_id}
        )
    except Exception:
        return None


async def upsert_slot(db: AsyncDatabase, business_id, start_at: datetime, end_at: datetime, capacity: int) -> dict:
    """Idempotent slot creation used by the seed and admin endpoints."""
    await db.availability_slots.update_one(
        {"business_id": business_id, "start_at": start_at, "end_at": end_at},
        {
            "$setOnInsert": {
                "business_id": business_id,
                "start_at": start_at,
                "end_at": end_at,
                "capacity": capacity,
                "booked_count": 0,
                "enabled": True,
                "created_at": utc_now(),
            }
        },
        upsert=True,
    )
    return await db.availability_slots.find_one(
        {"business_id": business_id, "start_at": start_at, "end_at": end_at}
    )


async def create_slot(db: AsyncDatabase, business_id, start_at: datetime, end_at: datetime, capacity: int) -> dict | None:
    try:
        result = await db.availability_slots.insert_one(
            {
                "business_id": business_id,
                "start_at": start_at,
                "end_at": end_at,
                "capacity": capacity,
                "booked_count": 0,
                "enabled": True,
                "created_at": utc_now(),
            }
        )
    except DuplicateKeyError:
        return None
    return await db.availability_slots.find_one({"_id": result.inserted_id})


async def find_available(
    db: AsyncDatabase, business_id, start_utc: datetime, end_utc: datetime, limit: int = 5
) -> list[dict]:
    cursor = (
        db.availability_slots.find(
            {
                "business_id": business_id,
                "enabled": True,
                "start_at": {"$gte": start_utc, "$lt": end_utc},
                "$expr": {"$lt": ["$booked_count", "$capacity"]},
            }
        )
        .sort("start_at", 1)
        .limit(limit)
    )
    return [doc async for doc in cursor]


async def list_range(
    db: AsyncDatabase, business_id, start_utc: datetime, end_utc: datetime
) -> list[dict]:
    cursor = db.availability_slots.find(
        {"business_id": business_id, "start_at": {"$gte": start_utc, "$lt": end_utc}}
    ).sort("start_at", 1)
    return [doc async for doc in cursor]


async def find_overlap(db: AsyncDatabase, business_id, start_utc: datetime, end_utc: datetime) -> dict | None:
    """Any enabled slot that intersects the window blocks creation."""
    return await db.availability_slots.find_one(
        {
            "business_id": business_id,
            "enabled": True,
            "start_at": {"$lt": end_utc},
            "end_at": {"$gt": start_utc},
        }
    )


async def delete_slot(db: AsyncDatabase, business_id, slot_id) -> bool:
    result = await db.availability_slots.delete_one(
        {"_id": ObjectId(slot_id), "business_id": business_id}
    )
    return result.deleted_count == 1


async def try_increment(
    db: AsyncDatabase, business_id, slot_id, session: AsyncClientSession | None = None
) -> bool:
    """Conditional slot increment; fails when the slot is full/disabled."""
    result = await db.availability_slots.update_one(
        {
            "_id": ObjectId(slot_id),
            "business_id": business_id,
            "enabled": True,
            "$expr": {"$lt": ["$booked_count", "$capacity"]},
        },
        {"$inc": {"booked_count": 1}, "$set": {"updated_at": utc_now()}},
        session=session,
    )
    return result.modified_count == 1


async def decrement(
    db: AsyncDatabase, business_id, slot_id, session: AsyncClientSession | None = None
) -> None:
    await db.availability_slots.update_one(
        {"_id": ObjectId(slot_id), "business_id": business_id, "booked_count": {"$gt": 0}},
        {"$inc": {"booked_count": -1}, "$set": {"updated_at": utc_now()}},
        session=session,
    )


async def update_slot(db: AsyncDatabase, business_id, slot_id, patch: dict) -> dict | None:
    patch["updated_at"] = utc_now()
    await db.availability_slots.update_one(
        {"_id": ObjectId(slot_id), "business_id": business_id}, {"$set": patch}
    )
    return await get_by_id(db, business_id, slot_id)

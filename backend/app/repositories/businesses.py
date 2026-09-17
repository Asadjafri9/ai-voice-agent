from bson import ObjectId
from pymongo.asynchronous.database import AsyncDatabase

from app.core.time import utc_now


async def get_by_id(db: AsyncDatabase, business_id) -> dict | None:
    return await db.businesses.find_one({"_id": ObjectId(business_id) if isinstance(business_id, str) else business_id})


async def get_by_slug(db: AsyncDatabase, slug: str) -> dict | None:
    return await db.businesses.find_one({"slug": slug})


async def find_by_phone_number_id(db: AsyncDatabase, phone_number_id: str) -> dict | None:
    return await db.businesses.find_one({"voice.vapi_phone_number_id": phone_number_id, "active": True})


async def find_by_assistant_id(db: AsyncDatabase, assistant_id: str) -> dict | None:
    return await db.businesses.find_one({"voice.vapi_assistant_id": assistant_id, "active": True})


async def update(db: AsyncDatabase, business_id, patch: dict) -> dict | None:
    patch["updated_at"] = utc_now()
    await db.businesses.update_one({"_id": business_id}, {"$set": patch})
    return await get_by_id(db, business_id)


async def set_voice_sync(db: AsyncDatabase, business_id, status: str, extra: dict | None = None) -> None:
    patch = {"voice.sync_status": status, "updated_at": utc_now()}
    if extra:
        patch.update(extra)
    await db.businesses.update_one({"_id": business_id}, {"$set": patch})

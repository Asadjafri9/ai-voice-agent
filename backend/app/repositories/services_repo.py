from bson import ObjectId
from pymongo.asynchronous.database import AsyncDatabase

from app.core.time import utc_now


async def list_all(db: AsyncDatabase, business_id) -> list[dict]:
    cursor = db.services.find({"business_id": business_id}).sort("name", 1)
    return [doc async for doc in cursor]


async def list_active(db: AsyncDatabase, business_id) -> list[dict]:
    cursor = db.services.find({"business_id": business_id, "active": True}).sort("name", 1)
    return [doc async for doc in cursor]


async def get_by_slug(db: AsyncDatabase, business_id, slug: str) -> dict | None:
    return await db.services.find_one({"business_id": business_id, "slug": slug})


async def get_by_id(db: AsyncDatabase, business_id, service_id) -> dict | None:
    return await db.services.find_one({"_id": ObjectId(service_id), "business_id": business_id})


async def create(db: AsyncDatabase, business_id, data: dict) -> dict:
    now = utc_now()
    doc = {**data, "business_id": business_id, "created_at": now, "updated_at": now}
    result = await db.services.insert_one(doc)
    return await db.services.find_one({"_id": result.inserted_id})


async def update(db: AsyncDatabase, business_id, service_id, patch: dict) -> dict | None:
    patch["updated_at"] = utc_now()
    await db.services.update_one(
        {"_id": ObjectId(service_id), "business_id": business_id}, {"$set": patch}
    )
    return await get_by_id(db, business_id, service_id)

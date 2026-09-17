from bson import ObjectId
from pymongo.asynchronous.database import AsyncDatabase

from app.core.time import utc_now
from app.repositories.customers import decode_cursor, encode_cursor


async def get_by_vapi_id(db: AsyncDatabase, business_id, vapi_call_id: str) -> dict | None:
    return await db.calls.find_one({"business_id": business_id, "vapi_call_id": vapi_call_id})


async def get_by_id(db: AsyncDatabase, business_id, call_id) -> dict | None:
    try:
        return await db.calls.find_one({"_id": ObjectId(call_id), "business_id": business_id})
    except Exception:
        return None


async def upsert(db: AsyncDatabase, business_id, vapi_call_id: str, set_fields: dict, set_on_insert: dict | None = None) -> dict:
    """Merge non-null fields; never erases earlier final data."""
    update_set = {key: value for key, value in set_fields.items() if value is not None}
    update_set["updated_at"] = utc_now()
    update: dict = {"$set": update_set}
    insert_fields = {"business_id": business_id, "vapi_call_id": vapi_call_id, "created_at": utc_now()}
    if set_on_insert:
        insert_fields.update(set_on_insert)
    update["$setOnInsert"] = insert_fields
    await db.calls.update_one(
        {"business_id": business_id, "vapi_call_id": vapi_call_id}, update, upsert=True
    )
    return await get_by_vapi_id(db, business_id, vapi_call_id)


async def set_fields(db: AsyncDatabase, business_id, vapi_call_id: str, fields: dict) -> None:
    fields = {key: value for key, value in fields.items() if value is not None}
    fields["updated_at"] = utc_now()
    await db.calls.update_one(
        {"business_id": business_id, "vapi_call_id": vapi_call_id},
        {"$set": fields, "$setOnInsert": {"business_id": business_id, "vapi_call_id": vapi_call_id, "created_at": utc_now()}},
        upsert=True,
    )


async def merge_flags(db: AsyncDatabase, business_id, vapi_call_id: str, flags: dict) -> None:
    """Record backend-observed call context used for outcome derivation."""
    flag_fields = {f"context.{key}": value for key, value in flags.items()}
    await set_fields(db, business_id, vapi_call_id, flag_fields)


async def list_calls(
    db: AsyncDatabase, business_id, cursor: str | None, outcome: str | None, limit: int
) -> tuple[list[dict], str | None]:
    query: dict = {"business_id": business_id}
    last_id = decode_cursor(cursor)
    if last_id:
        query["_id"] = {"$lt": last_id}
    if outcome:
        query["outcome"] = outcome
    docs = [doc async for doc in db.calls.find(query).sort("_id", -1).limit(limit + 1)]
    next_cursor = encode_cursor(docs[limit - 1]["_id"]) if len(docs) > limit else None
    return docs[:limit], next_cursor


async def count_started_since(db: AsyncDatabase, business_id, since) -> int:
    return await db.calls.count_documents({"business_id": business_id, "started_at": {"$gte": since}})


async def outcomes_since(db: AsyncDatabase, business_id, since) -> list[dict]:
    cursor = db.calls.find(
        {"business_id": business_id, "started_at": {"$gte": since}},
        {"outcome": 1},
    )
    return [doc async for doc in cursor]

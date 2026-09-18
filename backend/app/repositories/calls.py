import base64
import json

from bson import ObjectId
from pymongo.asynchronous.database import AsyncDatabase

from app.core.time import ensure_utc, parse_instant, utc_now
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


def _decode_call_cursor(cursor: str | None):
    """Call cursors encode the (sort_key, _id) pair for stable pagination."""
    if not cursor:
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(cursor.encode()).decode())
        return parse_instant(data.get("k")), ObjectId(data["id"])
    except Exception:
        # Legacy cursors only held the _id.
        last_id = decode_cursor(cursor)
        return (None, last_id) if last_id else None


def _encode_call_cursor(doc: dict) -> str:
    key = ensure_utc(doc["_sort"]).isoformat()
    return base64.urlsafe_b64encode(json.dumps({"k": key, "id": str(doc["_id"])}).encode()).decode()


async def list_calls(
    db: AsyncDatabase,
    business_id,
    cursor: str | None,
    outcome: str | None,
    limit: int,
    start_utc=None,
    end_utc=None,
) -> tuple[list[dict], str | None]:
    """Most recent trusted start time first (falls back to creation time).

    `outcome=processing` is a synthetic filter matching calls still missing
    final details, regardless of the stored provider outcome.
    """
    query: dict = {"business_id": business_id}
    if outcome == "processing":
        query["$or"] = [{"ended_at": None}, {"summary_status": "pending"}]
    elif outcome:
        query["outcome"] = outcome

    decoded = _decode_call_cursor(cursor)
    pipeline: list[dict] = [
        {"$match": query},
        {"$addFields": {"_sort": {"$ifNull": ["$started_at", "$created_at"]}}},
    ]
    if start_utc or end_utc:
        bounds: dict = {}
        if start_utc:
            bounds["$gte"] = start_utc
        if end_utc:
            bounds["$lt"] = end_utc
        pipeline.append({"$match": {"_sort": bounds}})
    if decoded and decoded[1] is not None:
        key, last_id = decoded
        if key is not None:
            pipeline.append(
                {
                    "$match": {
                        "$or": [
                            {"_sort": {"$lt": key}},
                            {"_sort": key, "_id": {"$lt": last_id}},
                        ]
                    }
                }
            )
        else:
            pipeline.append({"$match": {"_id": {"$lt": last_id}}})
    pipeline += [{"$sort": {"_sort": -1, "_id": -1}}, {"$limit": limit + 1}]

    cursor = await db.calls.aggregate(pipeline)
    docs = [doc async for doc in cursor]
    next_cursor = _encode_call_cursor(docs[limit - 1]) if len(docs) > limit else None
    for doc in docs:
        doc.pop("_sort", None)
    return docs[:limit], next_cursor


async def count_started_since(db: AsyncDatabase, business_id, since) -> int:
    return await db.calls.count_documents({"business_id": business_id, "started_at": {"$gte": since}})


async def outcomes_since(db: AsyncDatabase, business_id, since) -> list[dict]:
    cursor = db.calls.find(
        {"business_id": business_id, "started_at": {"$gte": since}},
        {"outcome": 1},
    )
    return [doc async for doc in cursor]

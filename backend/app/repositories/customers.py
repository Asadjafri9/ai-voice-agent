import base64
import json

from bson import ObjectId
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.core.time import utc_now


def encode_cursor(last_id) -> str:
    return base64.urlsafe_b64encode(json.dumps({"id": str(last_id)}).encode()).decode()


def decode_cursor(cursor: str | None):
    if not cursor:
        return None
    try:
        return ObjectId(json.loads(base64.urlsafe_b64decode(cursor.encode()).decode())["id"])
    except Exception:
        return None


async def upsert_by_phone(
    db: AsyncDatabase, business_id, phone: str, data: dict, session: AsyncClientSession | None = None
) -> dict:
    now = utc_now()
    update = {
        "$set": {**{k: v for k, v in data.items() if v is not None}, "updated_at": now},
        "$setOnInsert": {"business_id": business_id, "phone": phone, "created_at": now},
    }
    try:
        await db.customers.update_one(
            {"business_id": business_id, "phone": phone}, update, upsert=True, session=session
        )
    except DuplicateKeyError:
        pass  # another request won the upsert; fall through to the read
    return await db.customers.find_one({"business_id": business_id, "phone": phone}, session=session)


async def get_by_id(db: AsyncDatabase, business_id, customer_id) -> dict | None:
    try:
        return await db.customers.find_one({"_id": ObjectId(customer_id), "business_id": business_id})
    except Exception:
        return None


async def list_customers(
    db: AsyncDatabase, business_id, cursor: str | None, search: str | None, limit: int
) -> tuple[list[dict], str | None]:
    query: dict = {"business_id": business_id}
    last_id = decode_cursor(cursor)
    if last_id:
        query["_id"] = {"$lt": last_id}
    if search:
        query["$or"] = [
            {"name": {"$regex": search, "$options": "i"}},
            {"phone": {"$regex": search}},
        ]
    docs = [doc async for doc in db.customers.find(query).sort("_id", -1).limit(limit + 1)]
    next_cursor = encode_cursor(docs[limit - 1]["_id"]) if len(docs) > limit else None
    return docs[:limit], next_cursor

from datetime import datetime

from bson import ObjectId
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.core.time import utc_now
from app.repositories.customers import decode_cursor, encode_cursor


async def get_by_id(db: AsyncDatabase, business_id, appointment_id, session=None) -> dict | None:
    try:
        return await db.appointments.find_one(
            {"_id": ObjectId(appointment_id), "business_id": business_id}, session=session
        )
    except Exception:
        return None


async def find_by_call(db: AsyncDatabase, business_id, vapi_call_id: str, session=None) -> dict | None:
    return await db.appointments.find_one(
        {"business_id": business_id, "vapi_call_id": vapi_call_id}, session=session
    )


async def insert(db: AsyncDatabase, doc: dict, session: AsyncClientSession | None = None) -> dict | None:
    doc.setdefault("created_at", utc_now())
    doc.setdefault("updated_at", utc_now())
    try:
        result = await db.appointments.insert_one(doc, session=session)
    except DuplicateKeyError:
        return None
    return await db.appointments.find_one({"_id": result.inserted_id}, session=session)


def _transition_update(to_status: str, actor: str) -> dict:
    """Status transitions record both the audit history and a dedicated
    `{status}_at` timestamp. Transition timestamps — not `updated_at` — drive
    metrics like "visits completed today". Reverting to `confirmed` clears the
    terminal timestamps so an undone completion is not counted."""
    now = utc_now()
    update: dict = {
        "$set": {"status": to_status, "updated_at": now},
        "$push": {"status_history": {"status": to_status, "at": now, "actor": actor}},
    }
    if to_status == "confirmed":
        update["$unset"] = {"completed_at": "", "no_show_at": "", "cancelled_at": ""}
    else:
        update["$set"][f"{to_status}_at"] = now
    return update


async def conditional_status_update(
    db: AsyncDatabase, business_id, appointment_id, from_status: str, to_status: str, session=None, actor: str = "admin"
) -> bool:
    result = await db.appointments.update_one(
        {"_id": ObjectId(appointment_id), "business_id": business_id, "status": from_status},
        _transition_update(to_status, actor),
        session=session,
    )
    return result.modified_count == 1


async def set_status(db: AsyncDatabase, business_id, appointment_id, status: str, actor: str = "admin") -> dict | None:
    await db.appointments.update_one(
        {"_id": ObjectId(appointment_id), "business_id": business_id},
        _transition_update(status, actor),
    )
    return await get_by_id(db, business_id, appointment_id)


async def list_appointments(
    db: AsyncDatabase,
    business_id,
    cursor: str | None,
    limit: int,
    start: datetime | None = None,
    end: datetime | None = None,
    status: str | None = None,
) -> tuple[list[dict], str | None]:
    query: dict = {"business_id": business_id}
    last_id = decode_cursor(cursor)
    if last_id:
        query["_id"] = {"$lt": last_id}
    if start or end:
        window: dict = {}
        if start:
            window["$gte"] = start
        if end:
            window["$lt"] = end
        query["start_at"] = window
    if status:
        query["status"] = status
    docs = [doc async for doc in db.appointments.find(query).sort("_id", -1).limit(limit + 1)]
    next_cursor = encode_cursor(docs[limit - 1]["_id"]) if len(docs) > limit else None
    return docs[:limit], next_cursor


async def list_for_customer(db: AsyncDatabase, business_id, customer_id, limit: int = 50) -> list[dict]:
    cursor = (
        db.appointments.find({"business_id": business_id, "customer_id": ObjectId(customer_id)})
        .sort("start_at", -1)
        .limit(limit)
    )
    return [doc async for doc in cursor]


async def count_created_since(db: AsyncDatabase, business_id, since: datetime) -> int:
    return await db.appointments.count_documents(
        {"business_id": business_id, "created_at": {"$gte": since}}
    )


async def upcoming(db: AsyncDatabase, business_id, after: datetime, limit: int = 5) -> list[dict]:
    cursor = (
        db.appointments.find({"business_id": business_id, "status": "confirmed", "start_at": {"$gte": after}})
        .sort("start_at", 1)
        .limit(limit)
    )
    return [doc async for doc in cursor]

import hashlib
import json
from datetime import timedelta

from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.core.time import utc_now


def fingerprint(*parts) -> str:
    payload = json.dumps(parts, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


async def claim(db: AsyncDatabase, provider: str, business_id, call_id: str, message_type: str, fp: str, ttl_days: int = 7) -> bool:
    """Return True when this event still needs processing.

    "Received" and "processed" are separate states: a claimed event is only
    marked processed after the related write succeeds. A retry of an event
    whose processing failed is reprocessed; a retry of a completed event is a
    duplicate.
    """
    now = utc_now()
    try:
        await db.integration_events.insert_one(
            {
                "provider": provider,
                "business_id": business_id,
                "call_id": call_id,
                "message_type": message_type,
                "fingerprint": fp,
                "processed": False,
                "received_at": now,
                "expires_at": now + timedelta(days=ttl_days),
            }
        )
        return True
    except DuplicateKeyError:
        existing = await db.integration_events.find_one({"fingerprint": fp}, {"processed": 1, "processed_at": 1})
        # Legacy rows only stored processed_at; treat either marker as done.
        return not (existing and (existing.get("processed") or existing.get("processed_at")))


async def mark_processed(db: AsyncDatabase, fp: str) -> None:
    await db.integration_events.update_one(
        {"fingerprint": fp},
        {"$set": {"processed": True, "processed_at": utc_now()}},
    )


async def count_stale_unprocessed(db: AsyncDatabase, provider: str, business_id, older_than) -> int:
    """Events received a while ago but never marked processed — retries stopped."""
    return await db.integration_events.count_documents(
        {
            "provider": provider,
            "business_id": business_id,
            "processed": False,
            "received_at": {"$lt": older_than},
        }
    )

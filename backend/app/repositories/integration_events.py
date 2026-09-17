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
    """Return True when this event was not processed before (dedupes retries)."""
    try:
        await db.integration_events.insert_one(
            {
                "provider": provider,
                "business_id": business_id,
                "call_id": call_id,
                "message_type": message_type,
                "fingerprint": fp,
                "processed_at": utc_now(),
                "expires_at": utc_now() + timedelta(days=ttl_days),
            }
        )
        return True
    except DuplicateKeyError:
        return False

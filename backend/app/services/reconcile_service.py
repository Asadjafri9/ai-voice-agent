"""Reconcile local call documents with the remote Vapi call record.

Runs on demand (call detail fallback, admin "Retry sync"), periodically for
incomplete calls from the last 24 hours, and once at startup as a backfill.
Every attempt is tracked on the call document (reconcile_attempts,
last_reconcile_at, last_reconcile_error) with safe error codes only — never
provider secrets or raw error bodies.
"""

import logging
from datetime import timedelta

import httpx
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import get_settings
from app.core.time import utc_now
from app.integrations.vapi.client import get_call as vapi_get_call
from app.integrations.vapi.messages import message_from_remote_call
from app.repositories import calls
from app.services.call_service import finalize_call, lifecycle_update

logger = logging.getLogger("app.reconcile")

MAX_ATTEMPTS = 8
STALE_AFTER_SECONDS = 120
SWEEP_WINDOW = timedelta(hours=24)


def _error_code(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        return "REMOTE_NOT_FOUND" if status == 404 else f"HTTP_{status}"
    if isinstance(exc, httpx.TimeoutException):
        return "TIMEOUT"
    return "NETWORK_ERROR"


def _incomplete(doc: dict) -> bool:
    return doc.get("ended_at") is None or doc.get("summary_status") == "pending"


async def reconcile_call(db: AsyncDatabase, business: dict, call_doc: dict) -> dict | None:
    """Fetch the remote call and hydrate lifecycle fields. Idempotent."""
    vapi_call_id = call_doc.get("vapi_call_id")
    if not vapi_call_id:
        return call_doc

    attempts = int(call_doc.get("reconcile_attempts") or 0) + 1
    try:
        remote = await vapi_get_call(vapi_call_id)
    except Exception as exc:  # noqa: BLE001 - record a safe code, never the raw error
        code = _error_code(exc)
        logger.warning(
            "call reconciliation fetch failed",
            extra={"vapi_call_id": vapi_call_id, "error_code": code},
        )
        try:
            await calls.set_fields(
                db,
                business["_id"],
                vapi_call_id,
                {
                    "reconcile_attempts": attempts,
                    "last_reconcile_at": utc_now(),
                    "last_reconcile_error": code,
                },
            )
        except Exception:
            pass
        return None

    message = message_from_remote_call(remote)
    update = lifecycle_update(message)
    if not update.get("status"):
        update["status"] = remote.get("status") or "ended"
    update.update(
        {
            "reconcile_attempts": attempts,
            "last_reconcile_at": utc_now(),
            "last_reconcile_error": None,
        }
    )
    await calls.upsert(db, business["_id"], vapi_call_id, update)
    doc = await finalize_call(db, business["_id"], vapi_call_id)
    logger.info(
        "call reconciled",
        extra={"vapi_call_id": vapi_call_id, "error_code": doc.get("outcome")},
    )
    return doc


async def reconcile_stale_calls(db: AsyncDatabase, business: dict, limit: int = 20) -> dict:
    """Repair incomplete calls from the last 24 hours for one business."""
    if not get_settings().vapi_api_key:
        return {"attempted": 0, "repaired": 0, "failed": 0}

    cutoff = utc_now() - timedelta(seconds=STALE_AFTER_SECONDS)
    window_start = utc_now() - SWEEP_WINDOW
    cursor = (
        db.calls.find(
            {
                "business_id": business["_id"],
                "created_at": {"$gte": window_start, "$lt": cutoff},
                "$or": [{"ended_at": None}, {"ended_at": {"$exists": False}}, {"summary_status": "pending"}],
                # $lt does not match missing/null — treat absent counters as zero.
                "$nor": [{"reconcile_attempts": {"$gte": MAX_ATTEMPTS}}],
            }
        )
        .sort("created_at", 1)
        .limit(limit)
    )
    stats = {"attempted": 0, "repaired": 0, "failed": 0}
    async for doc in cursor:
        stats["attempted"] += 1
        result = await reconcile_call(db, business, doc)
        if result is not None and not _incomplete(result):
            stats["repaired"] += 1
        else:
            stats["failed"] += 1
    return stats


async def reconcile_all_businesses(db: AsyncDatabase, limit: int = 20) -> None:
    """Sweep every active business for stale calls (startup backfill + periodic)."""
    cursor = db.businesses.find({"active": True})
    async for business in cursor:
        try:
            stats = await reconcile_stale_calls(db, business, limit=limit)
            if stats["attempted"]:
                logger.info(
                    "reconciliation sweep",
                    extra={"business_id": str(business["_id"]), **stats},
                )
        except Exception:
            logger.exception("reconciliation sweep failed", extra={"business_id": str(business.get("_id"))})

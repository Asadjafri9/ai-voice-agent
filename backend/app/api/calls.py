import logging

from fastapi import APIRouter, Depends, Query
from pymongo.asynchronous.database import AsyncDatabase

from app.api.deps import AdminContext, get_admin_context, get_db
from app.core.errors import not_found
from app.core.time import ensure_utc, range_bounds, utc_now
from app.repositories import appointments, calls
from app.schemas.common import public_doc
from app.services import reconcile_service
from app.services.call_service import derive_outcome

logger = logging.getLogger("app.calls")

router = APIRouter(tags=["calls"])

# A call whose final details are still missing this long after it started is
# shown as delayed and offered a manual retry.
DELAYED_AFTER_SECONDS = 120


def _call_view(doc: dict, drop: tuple[str, ...] = ("transcript", "messages", "structured_output")) -> dict:
    view = public_doc(doc, drop=drop)
    started_or_created = doc.get("started_at") or doc.get("created_at")
    view["final_pending"] = doc.get("ended_at") is None or doc.get("summary_status") == "pending"
    view["delayed"] = bool(
        view["final_pending"]
        and started_or_created is not None
        and (utc_now() - ensure_utc(started_or_created)).total_seconds() > DELAYED_AFTER_SECONDS
    )
    # Owner-facing lifecycle state — distinct from the provider outcome.
    if doc.get("ended_at") is None:
        view["state"] = "in_call"
    elif doc.get("summary_status") == "pending":
        view["state"] = "needs_review" if view["delayed"] else "finishing"
    elif doc.get("outcome") in (None, "unknown"):
        view["state"] = "needs_review"
    else:
        view["state"] = "ready"
    if doc.get("caller_phone"):
        view["caller_label"] = doc["caller_phone"]
    elif doc.get("call_type") == "webCall":
        view["caller_label"] = "Web call"
    else:
        view["caller_label"] = "Unknown caller"
    return view


@router.get("/calls")
async def list_calls(
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncDatabase = Depends(get_db),
    cursor: str | None = None,
    outcome: str | None = Query(default=None, max_length=40),
    from_: str | None = Query(default=None, alias="from", max_length=40),
    to: str | None = Query(default=None, max_length=40),
    limit: int = Query(default=25, ge=1, le=100),
) -> dict:
    start_utc, end_utc = range_bounds(ctx.business["timezone"], from_, to)
    docs, next_cursor = await calls.list_calls(
        db, ctx.business_id, cursor, outcome, limit, start_utc, end_utc
    )
    return {
        "calls": [_call_view(doc) for doc in docs],
        "next_cursor": next_cursor,
        "timezone": ctx.business["timezone"],
    }


@router.get("/calls/{call_id}")
async def get_call(
    call_id: str,
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncDatabase = Depends(get_db),
) -> dict:
    doc = await calls.get_by_id(db, ctx.business_id, call_id)
    if not doc:
        raise not_found("Call")

    # Fallback reconciliation only — the periodic sweep and webhooks are the
    # primary repair mechanisms.
    if (
        doc.get("vapi_call_id")
        and (doc.get("summary_status") == "pending" or doc.get("ended_at") is None)
        and int(doc.get("reconcile_attempts") or 0) < reconcile_service.MAX_ATTEMPTS
    ):
        reconciled = await reconcile_service.reconcile_call(db, ctx.business, doc)
        if reconciled:
            doc = reconciled

    appointment = None
    if doc.get("appointment_id"):
        appointment = await appointments.get_by_id(db, ctx.business_id, doc["appointment_id"])

    return {
        "call": _call_view(doc, drop=()),
        "appointment": public_doc(appointment),
        "derived_outcome": derive_outcome(doc),
        "timezone": ctx.business["timezone"],
    }


@router.post("/calls/{call_id}/resync")
async def resync_call(
    call_id: str,
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncDatabase = Depends(get_db),
) -> dict:
    """Manual "Retry sync": fetch the remote call record and repair local data."""
    doc = await calls.get_by_id(db, ctx.business_id, call_id)
    if not doc:
        raise not_found("Call")
    reconciled = await reconcile_service.reconcile_call(db, ctx.business, doc)
    if reconciled is None:
        doc = await calls.get_by_id(db, ctx.business_id, call_id)
        return {"call": _call_view(doc, drop=()), "synced": False}
    return {"call": _call_view(reconciled, drop=()), "synced": True}

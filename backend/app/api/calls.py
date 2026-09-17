import logging

import httpx
from fastapi import APIRouter, Depends, Query
from pymongo.asynchronous.database import AsyncDatabase

from app.api.deps import AdminContext, get_admin_context, get_db
from app.core.errors import not_found
from app.integrations.vapi.client import get_call as vapi_get_call
from app.repositories import appointments, calls
from app.schemas.common import public_doc
from app.services.call_service import derive_outcome

logger = logging.getLogger("app.calls")

router = APIRouter(tags=["calls"])


@router.get("/calls")
async def list_calls(
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncDatabase = Depends(get_db),
    cursor: str | None = None,
    outcome: str | None = Query(default=None, max_length=40),
    limit: int = Query(default=25, ge=1, le=100),
) -> dict:
    docs, next_cursor = await calls.list_calls(db, ctx.business_id, cursor, outcome, limit)
    items = []
    for doc in docs:
        view = public_doc(doc, drop=("transcript", "messages", "structured_output"))
        items.append(view)
    return {"calls": items, "next_cursor": next_cursor}


@router.get("/calls/{call_id}")
async def get_call(
    call_id: str,
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncDatabase = Depends(get_db),
) -> dict:
    doc = await calls.get_by_id(db, ctx.business_id, call_id)
    if not doc:
        raise not_found("Call")

    # One idempotent reconciliation fetch when the structured summary is pending.
    if doc.get("summary_status") == "pending" and doc.get("vapi_call_id"):
        try:
            remote = await vapi_get_call(doc["vapi_call_id"])
            artifact = remote.get("artifact") or {}
            structured = None
            outputs = artifact.get("structuredOutputs") or {}
            for key in sorted(outputs.keys()):
                if isinstance(outputs[key], dict):
                    structured = outputs[key]
            structured = structured or artifact.get("structuredOutput")
            if isinstance(structured, dict) and structured.get("summary"):
                await calls.set_fields(
                    db,
                    ctx.business_id,
                    doc["vapi_call_id"],
                    {"summary": structured["summary"], "summary_status": "ready", "structured_output": structured},
                )
                doc = await calls.get_by_id(db, ctx.business_id, call_id)
        except (httpx.HTTPError, httpx.TimeoutException):
            logger.warning("vapi reconciliation fetch failed", extra={"vapi_call_id": doc["vapi_call_id"]})

    appointment = None
    if doc.get("appointment_id"):
        appointment = await appointments.get_by_id(db, ctx.business_id, doc["appointment_id"])

    return {
        "call": public_doc(doc),
        "appointment": public_doc(appointment),
        "derived_outcome": derive_outcome(doc),
    }

"""Call lifecycle processing: tenant resolution, status updates, end-of-call reports."""

import logging
from datetime import timedelta

from pymongo.asynchronous.database import AsyncDatabase

from app.core.errors import AppError
from app.core.time import utc_now
from app.integrations.vapi.messages import VapiServerMessage
from app.models.enums import CALL_OUTCOMES, SAFETY_KEYWORDS
from app.repositories import appointments, businesses, calls, integration_events
from app.core.config import get_settings

logger = logging.getLogger("app.calls")


async def resolve_business(db: AsyncDatabase, message: VapiServerMessage) -> dict:
    """Resolve the tenant strictly from trusted Vapi call metadata."""
    if message.phone_number_id:
        business = await businesses.find_by_phone_number_id(db, message.phone_number_id)
        if business and business.get("active"):
            return business
    if message.assistant_id:
        business = await businesses.find_by_assistant_id(db, message.assistant_id)
        if business and business.get("active"):
            return business
    raise AppError("TENANT_UNRESOLVED", "Could not resolve a business for this call.", http_status=401)


def _transcript_from_messages(messages: list) -> str | None:
    lines = []
    for msg in messages or []:
        role = msg.get("role") or "unknown"
        text = msg.get("message") or msg.get("content")
        if text:
            lines.append(f"{role}: {text}")
    return "\n".join(lines) or None


def _contains_safety_language(text: str | None) -> bool:
    if not text:
        return False
    lowered = text.lower()
    return any(keyword in lowered for keyword in SAFETY_KEYWORDS)


def derive_outcome(call_doc: dict) -> str:
    """Backend-derived outcome; AI analysis is only a display aid."""
    if call_doc.get("appointment_id"):
        return "appointment_booked"

    context = call_doc.get("context") or {}
    structured = call_doc.get("structured_output") or {}
    intent = str(structured.get("primary_intent") or "").lower()
    transcript = call_doc.get("transcript")

    if intent in {"emergency", "safety", "safety_redirect"} or (
        context.get("safety_redirect") or _contains_safety_language(transcript[:2000] if transcript else None)
    ):
        return "safety_redirect"
    if context.get("booking_failed") and context.get("requested_booking"):
        return "booking_failed"
    if context.get("outside_service_area"):
        return "unsupported_service_area"
    if context.get("no_slots") and context.get("requested_booking"):
        return "no_available_slot"
    if context.get("requested_booking") or structured.get("requested_booking"):
        ended = call_doc.get("ended_reason") or ""
        if "customer-ended-call" in ended or "silence" in ended or "customer-did-not-answer" in ended:
            return "caller_disconnected"
        return "caller_disconnected"
    if call_doc.get("ended_at"):
        return "information_only"
    return "unknown"


def lifecycle_update(message: VapiServerMessage) -> dict:
    """Build the call-document update from normalized message fields.

    Shared by the end-of-call webhook handler and remote reconciliation so both
    paths hydrate the same fields the same way.
    """
    settings = get_settings()
    structured = message.structured_output
    transcript = message.transcript or _transcript_from_messages(message.messages)
    started_at = message.started_at
    ended_at = message.ended_at
    duration = None
    if started_at and ended_at:
        duration = max(0, int((ended_at - started_at).total_seconds()))

    update = {
        "caller_phone": message.caller_phone,
        "call_type": message.call_type,
        "started_at": started_at,
        "ended_at": ended_at,
        "duration_seconds": duration,
        "ended_reason": message.ended_reason,
        "status": message.status,
        "transcript": transcript,
        "messages": message.messages or [],
        "structured_output": structured,
        "summary": (structured or {}).get("summary"),
        "summary_status": "ready" if (structured or {}).get("summary") else "pending",
        "intent": (structured or {}).get("primary_intent"),
        "transcript_expires_at": utc_now() + timedelta(days=settings.transcript_retention_days),
    }
    if structured:
        update["context.requested_booking"] = structured.get("requested_booking")
        intent = str(structured.get("primary_intent") or "").lower()
        if intent in {"emergency", "safety", "safety_redirect"}:
            update["context.safety_redirect"] = True
    return update


async def finalize_call(db: AsyncDatabase, business_id, vapi_call_id: str) -> dict:
    """Attach the linked appointment and derive the final outcome."""
    doc = await calls.get_by_vapi_id(db, business_id, vapi_call_id)
    if doc is None:
        return {}

    if not doc.get("appointment_id"):
        appointment = await appointments.find_by_call(db, business_id, vapi_call_id)
        if appointment:
            await calls.set_fields(
                db,
                business_id,
                vapi_call_id,
                {"appointment_id": appointment["_id"], "customer_id": appointment.get("customer_id")},
            )
            doc = await calls.get_by_vapi_id(db, business_id, vapi_call_id)

    outcome = derive_outcome(doc)
    if outcome != doc.get("outcome"):
        await calls.set_fields(db, business_id, vapi_call_id, {"outcome": outcome})
        doc["outcome"] = outcome
    return doc


async def handle_status_update(db: AsyncDatabase, business: dict, message: VapiServerMessage) -> dict:
    fp = integration_events.fingerprint(
        "vapi",
        business["_id"],
        message.call_id,
        "status-update",
        message.status,
        message.started_at,
        message.ended_at,
    )
    if not await integration_events.claim(db, "vapi", business["_id"], message.call_id, "status-update", fp):
        return {"duplicate": True}

    update = {
        "caller_phone": message.caller_phone,
        "call_type": message.call_type,
        "started_at": message.started_at,
        "ended_at": message.ended_at,
        "ended_reason": message.ended_reason,
        "status": message.status,
    }
    if message.started_at and message.ended_at:
        update["duration_seconds"] = max(0, int((message.ended_at - message.started_at).total_seconds()))

    doc = await calls.upsert(
        db,
        business["_id"],
        message.call_id,
        update,
        set_on_insert={"outcome": "unknown", "summary_status": "pending"},
    )
    if message.ended_at or (message.status or "") == "ended":
        # Attach any appointment and derive the outcome even if the richer
        # end-of-call report arrives late or never arrives.
        doc = await finalize_call(db, business["_id"], message.call_id)
    await integration_events.mark_processed(db, fp)
    return {"call_id": str(doc.get("_id", ""))}


async def handle_end_of_call_report(db: AsyncDatabase, business: dict, message: VapiServerMessage) -> dict:
    fp = integration_events.fingerprint(
        "vapi",
        business["_id"],
        message.call_id,
        "end-of-call-report",
        message.ended_at,
        message.transcript and len(message.transcript or ""),
    )
    if not await integration_events.claim(db, "vapi", business["_id"], message.call_id, "end-of-call-report", fp):
        return {"duplicate": True}

    update = lifecycle_update(message)
    # An end-of-call report is authoritative for a finished call even when the
    # "ended" status update arrives later or never arrives at all.
    if not update.get("status"):
        update["status"] = "ended"

    doc = await calls.upsert(
        db,
        business["_id"],
        message.call_id,
        update,
        set_on_insert={"outcome": "unknown"},
    )

    doc = await finalize_call(db, business["_id"], message.call_id)
    await integration_events.mark_processed(db, fp)

    logger.info("end-of-call processed", extra={"vapi_call_id": message.call_id, "error_code": doc.get("outcome")})
    return {"call_id": str(doc.get("_id", "")), "outcome": doc.get("outcome")}

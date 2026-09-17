"""Call lifecycle processing: tenant resolution, status updates, end-of-call reports."""

import logging
from datetime import timedelta

from pymongo.asynchronous.database import AsyncDatabase

from app.core.errors import AppError
from app.core.time import parse_instant, utc_now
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


def _transcript_from_artifact(artifact: dict) -> str | None:
    transcript = artifact.get("transcript")
    if transcript:
        return transcript
    messages = artifact.get("messages") or []
    lines = []
    for msg in messages:
        role = msg.get("role") or "unknown"
        text = msg.get("message") or msg.get("content")
        if text:
            lines.append(f"{role}: {text}")
    return "\n".join(lines) or None


def _structured_output(artifact: dict) -> dict | None:
    outputs = artifact.get("structuredOutputs") or {}
    if isinstance(outputs, dict) and outputs:
        # newest structured output wins
        for key in sorted(outputs.keys()):
            value = outputs[key]
            if isinstance(value, dict):
                return value
    single = artifact.get("structuredOutput")
    return single if isinstance(single, dict) else None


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


async def handle_status_update(db: AsyncDatabase, business: dict, message: VapiServerMessage) -> dict:
    call = message.call
    fp = integration_events.fingerprint("vapi", business["_id"], message.call_id, "status-update", call.get("status"), call.get("startedAt"))
    if not await integration_events.claim(db, "vapi", business["_id"], message.call_id, "status-update", fp):
        return {"duplicate": True}

    doc = await calls.upsert(
        db,
        business["_id"],
        message.call_id,
        {
            "caller_phone": message.caller_phone,
            "started_at": parse_instant(call.get("startedAt")),
            "status": call.get("status"),
        },
        set_on_insert={"outcome": "unknown", "summary_status": "pending"},
    )
    return {"call_id": str(doc["_id"])}


async def handle_end_of_call_report(db: AsyncDatabase, business: dict, message: VapiServerMessage) -> dict:
    call = message.call
    artifact = message.artifact
    settings = get_settings()

    fp = integration_events.fingerprint(
        "vapi",
        business["_id"],
        message.call_id,
        "end-of-call-report",
        call.get("endedAt"),
        artifact.get("transcript") and len(artifact.get("transcript") or ""),
    )
    if not await integration_events.claim(db, "vapi", business["_id"], message.call_id, "end-of-call-report", fp):
        return {"duplicate": True}

    structured = _structured_output(artifact)
    transcript = _transcript_from_artifact(artifact)
    ended_at = parse_instant(call.get("endedAt"))
    started_at = parse_instant(call.get("startedAt"))
    duration = None
    if started_at and ended_at:
        duration = max(0, int((ended_at - started_at).total_seconds()))

    update = {
        "caller_phone": message.caller_phone,
        "started_at": started_at,
        "ended_at": ended_at,
        "duration_seconds": duration,
        "ended_reason": call.get("endedReason"),
        "transcript": transcript,
        "messages": artifact.get("messages") or [],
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

    doc = await calls.upsert(
        db,
        business["_id"],
        message.call_id,
        update,
        set_on_insert={"outcome": "unknown"},
    )

    # Attach any appointment created during the call.
    if not doc.get("appointment_id"):
        appointment = await appointments.find_by_call(db, business["_id"], message.call_id)
        if appointment:
            await calls.set_fields(
                db,
                business["_id"],
                message.call_id,
                {"appointment_id": appointment["_id"], "customer_id": appointment.get("customer_id")},
            )
            doc = await calls.get_by_vapi_id(db, business["_id"], message.call_id)

    outcome = derive_outcome(doc)
    if outcome != doc.get("outcome"):
        await calls.set_fields(db, business["_id"], message.call_id, {"outcome": outcome})
        doc["outcome"] = outcome

    logger.info("end-of-call processed", extra={"vapi_call_id": message.call_id, "error_code": outcome})
    return {"call_id": str(doc["_id"]), "outcome": outcome}

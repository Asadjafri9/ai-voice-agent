"""Transactional booking engine.

book_appointment runs inside a MongoDB transaction:
  1. conditional slot increment (booked_count < capacity)
  2. customer upsert on (business_id, phone)
  3. appointment insert under unique (business_id, vapi_call_id)
Any failure aborts the whole transaction, so a slot is never consumed
without a matching appointment.
"""

import logging
import re
from datetime import timedelta

from bson import ObjectId
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

from app.core.errors import AppError, service_unavailable, validation_error
from app.core.time import ensure_utc, local_label, utc_now
from app.db.client import get_client
from app.repositories import appointments, calls, customers, services_repo, slots
from app.services.availability_service import check_service_area

logger = logging.getLogger("app.booking")


class ToolFailure(AppError):
    """Error surfaced to the model as a structured tool failure."""

    def __init__(self, code: str, message: str, retryable: bool = False):
        super().__init__(code, message, http_status=200, retryable=retryable)


def normalize_phone(raw: str) -> str | None:
    if not isinstance(raw, str):
        return None
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 10:
        return f"+1{digits}"
    if len(digits) == 11 and digits.startswith("1"):
        return f"+{digits}"
    if 7 <= len(digits) <= 15 and raw.strip().startswith("+"):
        return f"+{digits}"
    return None


def _appointment_view(appointment: dict, timezone_name: str, customer: dict | None = None) -> dict:
    view = {
        "appointment_id": str(appointment["_id"]),
        "status": appointment["status"],
        "service_slug": appointment.get("service_slug"),
        "start_at": ensure_utc(appointment["start_at"]).isoformat(),
        "end_at": ensure_utc(appointment["end_at"]).isoformat(),
        "label": local_label(appointment["start_at"], appointment["end_at"], timezone_name),
    }
    if customer:
        view["customer_name"] = customer.get("name")
    return view


async def book_appointment(
    db: AsyncDatabase,
    business: dict,
    vapi_call_id: str,
    args: dict,
) -> dict:
    """Execute the validated, atomic booking flow. Returns a result dict for the tool."""
    business_id = business["_id"]
    tz = business["timezone"]

    if not args.get("customer_confirmed"):
        raise ToolFailure("CONFIRMATION_REQUIRED", "The caller has not confirmed the booking yet.")

    existing = await appointments.find_by_call(db, business_id, vapi_call_id)
    if existing:
        customer = await customers.get_by_id(db, business_id, existing["customer_id"])
        return {"success": True, "appointment": _appointment_view(existing, tz, customer), "idempotent": True}

    customer_name = (args.get("customer_name") or "").strip()
    phone = normalize_phone(args.get("phone") or "")
    street = (args.get("street_address") or "").strip()
    city = (args.get("city") or "").strip()
    state = (args.get("state") or "").strip()
    zip_code = (args.get("zip_code") or "").strip()
    service_slug = (args.get("service_slug") or "").strip()
    issue = (args.get("issue") or "").strip()
    slot_id = args.get("slot_id")

    if not customer_name:
        raise ToolFailure("MISSING_CUSTOMER_NAME", "A customer name is required.")
    if not phone:
        raise ToolFailure("INVALID_PHONE", "A valid callback phone number is required.")
    if not street or not city or not state:
        raise ToolFailure("MISSING_ADDRESS", "A full service address is required.")
    if not issue:
        raise ToolFailure("MISSING_ISSUE", "A short description of the issue is required.")

    allowed, normalized_zip, area_error = check_service_area(business, zip_code)
    if not allowed:
        raise ToolFailure(area_error, "That ZIP code is outside the service area.")

    service = await services_repo.get_by_slug(db, business_id, service_slug)
    if not service or not service.get("active"):
        raise ToolFailure("UNKNOWN_SERVICE", "That service is not available.")

    slot = await slots.get_by_id(db, business_id, slot_id or "")
    if slot is None or not slot.get("enabled"):
        raise ToolFailure("SLOT_UNAVAILABLE", "That appointment time is no longer available.", retryable=True)
    if ensure_utc(slot["start_at"]) <= utc_now():
        raise ToolFailure("SLOT_UNAVAILABLE", "That appointment time has already passed.", retryable=True)
    if (slot["end_at"] - slot["start_at"]) < timedelta(minutes=service["duration_minutes"]):
        raise ToolFailure("SLOT_INCOMPATIBLE", "That time window is too short for this service.")

    client = get_client()
    try:
        async with client.start_session() as session:
            async with await session.start_transaction():
                # Idempotency inside the transaction as well.
                existing = await appointments.find_by_call(db, business_id, vapi_call_id, session=session)
                if existing:
                    customer = await customers.get_by_id(db, business_id, existing["customer_id"], )
                    return {"success": True, "appointment": _appointment_view(existing, tz, customer), "idempotent": True}

                incremented = await slots.try_increment(db, business_id, slot_id, session=session)
                if not incremented:
                    raise ToolFailure(
                        "SLOT_UNAVAILABLE",
                        "That appointment time was just taken.",
                        retryable=True,
                    )

                customer = await customers.upsert_by_phone(
                    db,
                    business_id,
                    phone,
                    {
                        "name": customer_name,
                        "address": {"street": street, "city": city, "state": state, "zip_code": normalized_zip},
                    },
                    session=session,
                )

                booked_at = utc_now()
                appointment = await appointments.insert(
                    db,
                    {
                        "business_id": business_id,
                        "customer_id": customer["_id"],
                        "service_id": service["_id"],
                        "service_slug": service["slug"],
                        "slot_id": ObjectId(slot_id),
                        "start_at": slot["start_at"],
                        "end_at": slot["end_at"],
                        "service_address": {"street": street, "city": city, "state": state, "zip_code": normalized_zip},
                        "issue": issue[:1000],
                        "status": "confirmed",
                        "confirmed_at": booked_at,
                        "status_history": [{"status": "confirmed", "at": booked_at, "actor": "ai_receptionist"}],
                        "source": "ai_phone",
                        "vapi_call_id": vapi_call_id,
                    },
                    session=session,
                )
                if appointment is None:
                    # Lost the race on the unique call index — treat as idempotent success.
                    raise _IdempotentRetry()
    except _IdempotentRetry:
        existing = await appointments.find_by_call(db, business_id, vapi_call_id)
        customer = await customers.get_by_id(db, business_id, existing["customer_id"]) if existing else None
        return {"success": True, "appointment": _appointment_view(existing, tz, customer), "idempotent": True}
    except ToolFailure:
        raise
    except PyMongoError as exc:
        logger.error("booking transaction failed", extra={"error_code": "DB_ERROR", "vapi_call_id": vapi_call_id})
        raise service_unavailable("Booking could not be completed right now.") from exc

    # Link the call record to the appointment (outside the transaction is fine).
    try:
        await calls.set_fields(
            db,
            business_id,
            vapi_call_id,
            {
                "appointment_id": appointment["_id"],
                "customer_id": customer["_id"],
                "intent": service["slug"],
                "context.booked": True,
            },
        )
    except PyMongoError:
        logger.warning("call link after booking failed", extra={"vapi_call_id": vapi_call_id})

    logger.info("appointment booked", extra={"appointment_id": str(appointment["_id"]), "vapi_call_id": vapi_call_id})
    return {"success": True, "appointment": _appointment_view(appointment, tz, customer)}


class _IdempotentRetry(Exception):
    pass


async def cancel_appointment(db: AsyncDatabase, business_id, appointment_id: str) -> dict:
    """Transactional cancellation: confirmed -> cancelled, decrement slot exactly once."""
    appointment = await appointments.get_by_id(db, business_id, appointment_id)
    if appointment is None:
        raise AppError("NOT_FOUND", "Appointment not found", http_status=404)
    if appointment["status"] == "cancelled":
        return appointment
    if appointment["status"] != "confirmed":
        raise AppError("APPOINTMENT_NOT_MODIFIABLE", "Only confirmed appointments can be cancelled.", http_status=409)

    client = get_client()
    async with client.start_session() as session:
        async with await session.start_transaction():
            transitioned = await appointments.conditional_status_update(
                db, business_id, appointment_id, "confirmed", "cancelled", session=session
            )
            if not transitioned:
                raise AppError("APPOINTMENT_NOT_MODIFIABLE", "Appointment could not be cancelled.", http_status=409)
            if appointment.get("slot_id"):
                await slots.decrement(db, business_id, appointment["slot_id"], session=session)
    return await appointments.get_by_id(db, business_id, appointment_id)


async def transition_status(db: AsyncDatabase, business_id, appointment_id: str, to_status: str) -> dict:
    """Admin status transitions.

    confirmed -> completed / no_show / cancelled; completed / no_show ->
    confirmed is the undo path for an accidental tap. Cancelled is final
    because the slot capacity was already released."""
    appointment = await appointments.get_by_id(db, business_id, appointment_id)
    if appointment is None:
        raise AppError("NOT_FOUND", "Appointment not found", http_status=404)
    current = appointment["status"]
    if to_status == current:
        return appointment
    if to_status == "cancelled":
        return await cancel_appointment(db, business_id, appointment_id)
    if current != "confirmed":
        if to_status == "confirmed" and current in {"completed", "no_show"}:
            return await appointments.set_status(db, business_id, appointment_id, "confirmed")
        raise AppError("APPOINTMENT_NOT_MODIFIABLE", "Only confirmed appointments can change status.", http_status=409)
    # completed / no_show do not release capacity.
    return await appointments.set_status(db, business_id, appointment_id, to_status)

"""Integration tests against a real MongoDB replica set (required for transactions).

Skipped automatically when MONGODB_URI is not configured. Uses the dedicated
ai_voice_agent_test database and cleans every collection per test.
"""

import asyncio

import pytest

from tests.conftest import (
    booking_args,
    fresh_db,
    requires_mongo,
    run,
    seed_business,
    seed_service,
    seed_slot,
)

pytestmark = requires_mongo


async def _booking_test_body(db, business, args, call_id="call_1"):
    from app.services.booking_service import book_appointment

    return await book_appointment(db, business, call_id, args)


def test_successful_booking_creates_records_and_increments_slot():
    async def body():
        client, db = await fresh_db()
        try:
            business = await seed_business(db)
            await seed_service(db, business["_id"])
            slot = await seed_slot(db, business["_id"])

            result = await _booking_test_body(db, business, booking_args(slot["_id"]))
            assert result["success"] is True

            appointment = await db.appointments.find_one({"business_id": business["_id"]})
            assert appointment["status"] == "confirmed"
            assert appointment["vapi_call_id"] == "call_1"

            customer = await db.customers.find_one({"_id": appointment["customer_id"]})
            assert customer["phone"] == "+12145551234"

            updated_slot = await db.availability_slots.find_one({"_id": slot["_id"]})
            assert updated_slot["booked_count"] == 1
        finally:
            await client.close()

    run(body())


def test_duplicate_tool_delivery_creates_one_appointment():
    async def body():
        client, db = await fresh_db()
        try:
            business = await seed_business(db)
            await seed_service(db, business["_id"])
            slot = await seed_slot(db, business["_id"])
            args = booking_args(slot["_id"])

            first = await _booking_test_body(db, business, args, call_id="call_dup")
            second = await _booking_test_body(db, business, args, call_id="call_dup")
            assert first["success"] and second["success"]
            assert second.get("idempotent") is True

            count = await db.appointments.count_documents({"business_id": business["_id"]})
            assert count == 1
            updated_slot = await db.availability_slots.find_one({"_id": slot["_id"]})
            assert updated_slot["booked_count"] == 1
        finally:
            await client.close()

    run(body())


def test_concurrent_calls_cannot_overbook_last_slot():
    async def body():
        client, db = await fresh_db()
        try:
            business = await seed_business(db)
            await seed_service(db, business["_id"])
            slot = await seed_slot(db, business["_id"], capacity=1)
            args = booking_args(slot["_id"])

            async def attempt(call_id):
                try:
                    return await _booking_test_body(db, business, args, call_id=call_id)
                except Exception as exc:
                    return exc

            results = await asyncio.gather(attempt("call_a"), attempt("call_b"))
            successes = [r for r in results if isinstance(r, dict) and r.get("success")]
            assert len(successes) == 1

            count = await db.appointments.count_documents({"business_id": business["_id"]})
            assert count == 1
            updated_slot = await db.availability_slots.find_one({"_id": slot["_id"]})
            assert updated_slot["booked_count"] == 1
        finally:
            await client.close()

    run(body())


def test_cancellation_decrements_slot_exactly_once():
    async def body():
        client, db = await fresh_db()
        try:
            business = await seed_business(db)
            await seed_service(db, business["_id"])
            slot = await seed_slot(db, business["_id"])
            result = await _booking_test_body(db, business, booking_args(slot["_id"]))
            appointment_id = result["appointment"]["appointment_id"]

            from app.services.booking_service import cancel_appointment

            cancelled = await cancel_appointment(db, business["_id"], appointment_id)
            assert cancelled["status"] == "cancelled"
            updated = await db.availability_slots.find_one({"_id": slot["_id"]})
            assert updated["booked_count"] == 0

            # Second cancel is idempotent and must not decrement again.
            await cancel_appointment(db, business["_id"], appointment_id)
            updated = await db.availability_slots.find_one({"_id": slot["_id"]})
            assert updated["booked_count"] == 0
        finally:
            await client.close()

    run(body())


def test_unsupported_zip_rejected_via_tool():
    async def body():
        client, db = await fresh_db()
        try:
            business = await seed_business(db)
            await seed_service(db, business["_id"])
            slot = await seed_slot(db, business["_id"])

            from app.services.tool_service import execute_tool

            result = await execute_tool(
                db, business, "call_zip", "book_appointment", booking_args(slot["_id"], zip_code="99999")
            )
            assert result["success"] is False
            assert result["error"]["code"] == "OUTSIDE_SERVICE_AREA"
            assert await db.appointments.count_documents({}) == 0
        finally:
            await client.close()

    run(body())


def test_unconfirmed_booking_rejected():
    async def body():
        client, db = await fresh_db()
        try:
            business = await seed_business(db)
            await seed_service(db, business["_id"])
            slot = await seed_slot(db, business["_id"])

            from app.services.tool_service import execute_tool

            result = await execute_tool(
                db,
                business,
                "call_nc",
                "book_appointment",
                booking_args(slot["_id"], customer_confirmed=False),
            )
            assert result["success"] is False
            assert result["error"]["code"] == "CONFIRMATION_REQUIRED"
            assert await db.appointments.count_documents({}) == 0
            slot_after = await db.availability_slots.find_one({"_id": slot["_id"]})
            assert slot_after["booked_count"] == 0
        finally:
            await client.close()

    run(body())


def test_cross_business_slot_rejected():
    async def body():
        client, db = await fresh_db()
        try:
            business_a = await seed_business(db)
            business_b = await seed_business(db, slug="other-co")
            await seed_service(db, business_a["_id"])
            other_slot = await seed_slot(db, business_b["_id"])

            from app.services.tool_service import execute_tool

            result = await execute_tool(
                db, business_a, "call_x", "book_appointment", booking_args(other_slot["_id"])
            )
            assert result["success"] is False
            assert result["error"]["code"] == "SLOT_UNAVAILABLE"
            slot_after = await db.availability_slots.find_one({"_id": other_slot["_id"]})
            assert slot_after["booked_count"] == 0
        finally:
            await client.close()

    run(body())


def test_failed_insert_rolls_back_slot_increment():
    """Force the appointment insert to fail inside the txn; slot must not be consumed."""
    async def body():
        client, db = await fresh_db()
        try:
            business = await seed_business(db)
            await seed_service(db, business["_id"])
            slot = await seed_slot(db, business["_id"])

            # Pre-create the unique (business_id, vapi_call_id) appointment so the
            # transactional insert collides — the outer idempotent path should win.
            from app.core.time import utc_now

            await db.appointments.insert_one(
                {
                    "business_id": business["_id"],
                    "customer_id": slot["_id"],
                    "service_id": slot["_id"],
                    "service_slug": "ac_repair",
                    "slot_id": slot["_id"],
                    "start_at": slot["start_at"],
                    "end_at": slot["end_at"],
                    "status": "confirmed",
                    "source": "ai_phone",
                    "vapi_call_id": "call_collide",
                    "created_at": utc_now(),
                    "updated_at": utc_now(),
                }
            )
            result = await _booking_test_body(db, business, booking_args(slot["_id"]), call_id="call_collide")
            assert result["success"] is True and result.get("idempotent") is True
            slot_after = await db.availability_slots.find_one({"_id": slot["_id"]})
            assert slot_after["booked_count"] == 0
        finally:
            await client.close()

    run(body())


def test_check_service_area_tool_flags_call_context():
    async def body():
        client, db = await fresh_db()
        try:
            business = await seed_business(db)
            from app.services.tool_service import execute_tool

            result = await execute_tool(db, business, "call_flag", "check_service_area", {"zip_code": "99999"})
            assert result["success"] is False
            call = await db.calls.find_one({"vapi_call_id": "call_flag"})
            assert call["context"]["outside_service_area"] is True
        finally:
            await client.close()

    run(body())


def test_end_of_call_report_idempotent_and_outcome():
    async def body():
        client, db = await fresh_db()
        try:
            business = await seed_business(db)
            from app.integrations.vapi.messages import parse_server_message
            from app.services.call_service import handle_end_of_call_report

            payload = {
                "message": {
                    "type": "end-of-call-report",
                    "call": {
                        "id": "call_eoc",
                        "phoneNumberId": "pn_test",
                        "customer": {"number": "+12145559999"},
                        "startedAt": "2026-09-17T14:00:00Z",
                        "endedAt": "2026-09-17T14:03:00Z",
                        "endedReason": "customer-ended-call",
                    },
                    "artifact": {
                        "transcript": "caller: hi\nbot: hello",
                        "structuredOutputs": {"so1": {"summary": "Asked about hours.", "primary_intent": "general_question", "requested_booking": False}},
                    },
                }
            }
            message = parse_server_message(payload)
            first = await handle_end_of_call_report(db, business, message)
            second = await handle_end_of_call_report(db, business, message)
            assert first.get("outcome") == "information_only"
            assert second.get("duplicate") is True

            count = await db.calls.count_documents({"business_id": business["_id"]})
            assert count == 1
            call = await db.calls.find_one({"vapi_call_id": "call_eoc"})
            assert call["duration_seconds"] == 180
            assert call["summary_status"] == "ready"
        finally:
            await client.close()

    run(body())


def test_session_lifecycle_against_db():
    async def body():
        client, db = await fresh_db()
        try:
            from app.auth.passwords import hash_password
            from app.auth.sessions import create_session, get_admin_for_session, hash_session_token, revoke_session
            from app.core.time import utc_now

            result = await db.admin_users.insert_one(
                {
                    "email": "owner@example.com",
                    "password_hash": hash_password("secret"),
                    "business_id": "b1",
                    "role": "admin",
                    "active": True,
                    "created_at": utc_now(),
                }
            )
            admin = await db.admin_users.find_one({"_id": result.inserted_id})
            token = await create_session(db, admin)
            session = await db.sessions.find_one({"token_hash": hash_session_token(token)})
            assert session["token_hash"] != token

            resolved = await get_admin_for_session(db, token)
            assert resolved["email"] == "owner@example.com"

            await revoke_session(db, token)
            assert await get_admin_for_session(db, token) is None
        finally:
            await client.close()

    run(body())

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


def test_status_update_uses_message_level_fields():
    """Current Vapi status events carry `status`/times at the message level."""
    async def body():
        client, db = await fresh_db()
        try:
            business = await seed_business(db)
            from app.integrations.vapi.messages import parse_server_message
            from app.services.call_service import handle_status_update

            payload = {
                "message": {
                    "type": "status-update",
                    "status": "in-progress",
                    "startedAt": "2026-09-17T14:00:00Z",
                    "call": {"id": "call_status", "phoneNumberId": "pn_test", "customer": {"number": "+12145550000"}},
                }
            }
            await handle_status_update(db, business, parse_server_message(payload))
            call = await db.calls.find_one({"vapi_call_id": "call_status"})
            assert call["status"] == "in-progress"
            assert call["started_at"] is not None
        finally:
            await client.close()

    run(body())


def test_end_of_call_current_shape_hydrates_everything():
    """Message-level lifecycle fields and {name, result} structured output."""
    async def body():
        client, db = await fresh_db()
        try:
            business = await seed_business(db)
            from app.integrations.vapi.messages import parse_server_message
            from app.services.call_service import handle_end_of_call_report

            payload = {
                "message": {
                    "type": "end-of-call-report",
                    "status": "ended",
                    "startedAt": "2026-09-17T14:00:00Z",
                    "endedAt": "2026-09-17T14:03:30Z",
                    "endedReason": "customer-ended-call",
                    "call": {"id": "call_eoc2", "phoneNumberId": "pn_test", "customer": {"number": "+12145559999"}},
                    "artifact": {
                        "transcript": "bot: hi\nuser: hello",
                        "structuredOutputs": {
                            "so_1": {
                                "name": "call_analysis",
                                "result": {"summary": "Asked about hours.", "primary_intent": "general_question", "requested_booking": False},
                            }
                        },
                    },
                }
            }
            result = await handle_end_of_call_report(db, business, parse_server_message(payload))
            assert result["outcome"] == "information_only"
            call = await db.calls.find_one({"vapi_call_id": "call_eoc2"})
            assert call["status"] == "ended"
            assert call["duration_seconds"] == 210
            assert call["ended_reason"] == "customer-ended-call"
            assert call["summary"] == "Asked about hours."
            assert call["summary_status"] == "ready"
            assert call["intent"] == "general_question"
            assert call["transcript"] == "bot: hi\nuser: hello"
        finally:
            await client.close()

    run(body())


def test_out_of_order_status_and_report_converge():
    """End-of-call before the ended status update must not lose fields."""
    async def body():
        client, db = await fresh_db()
        try:
            business = await seed_business(db)
            from app.integrations.vapi.messages import parse_server_message
            from app.services.call_service import handle_end_of_call_report, handle_status_update

            report = {
                "message": {
                    "type": "end-of-call-report",
                    "endedAt": "2026-09-17T14:03:00Z",
                    "endedReason": "customer-ended-call",
                    "startedAt": "2026-09-17T14:00:00Z",
                    "call": {"id": "call_order", "phoneNumberId": "pn_test"},
                    "artifact": {"transcript": "bot: bye"},
                }
            }
            ended_status = {
                "message": {
                    "type": "status-update",
                    "status": "ended",
                    "startedAt": "2026-09-17T14:00:00Z",
                    "endedAt": "2026-09-17T14:03:00Z",
                    "call": {"id": "call_order", "phoneNumberId": "pn_test"},
                }
            }
            await handle_end_of_call_report(db, business, parse_server_message(report))
            await handle_status_update(db, business, parse_server_message(ended_status))
            call = await db.calls.find_one({"vapi_call_id": "call_order"})
            assert call["ended_at"] is not None
            assert call["duration_seconds"] == 180
            assert call["transcript"] == "bot: bye"
            assert await db.calls.count_documents({}) == 1
        finally:
            await client.close()

    run(body())


def test_unprocessed_event_is_reprocessed_on_retry():
    """A claimed-but-unprocessed event is a failed delivery, not a duplicate."""
    async def body():
        client, db = await fresh_db()
        try:
            business = await seed_business(db)
            from app.repositories import integration_events

            fp = integration_events.fingerprint("vapi", business["_id"], "call_x", "status-update", "ended")
            assert await integration_events.claim(db, "vapi", business["_id"], "call_x", "status-update", fp) is True
            # Processing "fails" — mark_processed is never called.
            assert await integration_events.claim(db, "vapi", business["_id"], "call_x", "status-update", fp) is True
            await integration_events.mark_processed(db, fp)
            # Now the same delivery is a true duplicate.
            assert await integration_events.claim(db, "vapi", business["_id"], "call_x", "status-update", fp) is False
        finally:
            await client.close()

    run(body())


def test_booked_count_survives_status_change():
    """Completing an appointment must not reduce today's booked count."""
    async def body():
        client, db = await fresh_db()
        try:
            business = await seed_business(db)
            await seed_service(db, business["_id"])
            slot = await seed_slot(db, business["_id"])
            result = await _booking_test_body(db, business, booking_args(slot["_id"]))
            appointment_id = result["appointment"]["appointment_id"]

            from app.services import dashboard_service
            from app.services.booking_service import transition_status

            overview = await dashboard_service.overview(db, business, period="today")
            assert overview["metrics"]["appointments_booked"] == 1
            assert overview["metrics"]["visits_completed"] == 0

            await transition_status(db, business["_id"], appointment_id, "completed")

            overview = await dashboard_service.overview(db, business, period="today")
            assert overview["metrics"]["appointments_booked"] == 1  # history preserved
            assert overview["metrics"]["visits_completed"] == 1

            appointment = await db.appointments.find_one({"status": "completed"})
            assert appointment["completed_at"] is not None
            assert any(h["status"] == "completed" for h in appointment["status_history"])
        finally:
            await client.close()

    run(body())


def test_status_undo_clears_transition_timestamp():
    async def body():
        client, db = await fresh_db()
        try:
            business = await seed_business(db)
            await seed_service(db, business["_id"])
            slot = await seed_slot(db, business["_id"])
            result = await _booking_test_body(db, business, booking_args(slot["_id"]))
            appointment_id = result["appointment"]["appointment_id"]

            from app.services.booking_service import transition_status

            await transition_status(db, business["_id"], appointment_id, "no_show")
            reverted = await transition_status(db, business["_id"], appointment_id, "confirmed")
            assert reverted["status"] == "confirmed"
            assert "no_show_at" not in reverted
            # Cancelled is final — no undo.
            cancelled = await transition_status(db, business["_id"], appointment_id, "cancelled")
            assert cancelled["status"] == "cancelled"
        finally:
            await client.close()

    run(body())


def test_availability_local_time_overlap_and_hours():
    async def body():
        client, db = await fresh_db()
        try:
            business = await seed_business(db)
            await seed_service(db, business["_id"])
            from app.services import availability_service
            from app.core.errors import AppError

            # Pick the next Monday so working-hours checks pass.
            from datetime import timedelta

            from app.core.time import today_local

            day = today_local("America/Chicago") + timedelta(days=1)
            while day.strftime("%a").lower()[:3] not in {"mon", "sat"}:
                day += timedelta(days=1)
            date_str = day.isoformat()

            slot = await availability_service.create_slot(
                db, business, None, None, 1, date=date_str, start_time="09:00", end_time="11:00"
            )
            # 9 AM Central in September is 14:00 UTC (Mongo returns naive UTC).
            from app.core.time import ensure_utc as _utc

            assert _utc(slot["start_at"]).isoformat() == f"{date_str}T14:00:00+00:00"

            # Overlap with an enabled slot is rejected.
            try:
                await availability_service.create_slot(
                    db, business, None, None, 1, date=date_str, start_time="10:00", end_time="12:00"
                )
                assert False, "expected overlap error"
            except AppError as exc:
                assert exc.code == "SLOT_OVERLAP"

            # Outside working hours requires an explicit override.
            try:
                await availability_service.create_slot(
                    db, business, None, None, 1, date=date_str, start_time="20:00", end_time="22:00"
                )
                assert False, "expected working-hours error"
            except AppError as exc:
                assert exc.code == "OUTSIDE_WORKING_HOURS"
            late = await availability_service.create_slot(
                db, business, None, None, 1,
                date=date_str, start_time="20:00", end_time="22:00", allow_outside_hours=True,
            )
            # 8 PM Central rolls into the next UTC day (01:00 UTC).
            from datetime import timedelta as _td
            from app.core.time import local_day_bounds as _bounds

            local_start, _ = _bounds("America/Chicago", day)
            assert _utc(late["start_at"]) == local_start + _td(hours=20)
        finally:
            await client.close()

    run(body())


def test_slot_delete_only_empty_future():
    async def body():
        client, db = await fresh_db()
        try:
            business = await seed_business(db)
            await seed_service(db, business["_id"])
            slot = await seed_slot(db, business["_id"])
            booked = await _booking_test_body(db, business, booking_args(slot["_id"]))
            assert booked["success"]

            from app.services import availability_service
            from app.core.errors import AppError

            try:
                await availability_service.delete_slot(db, business["_id"], str(slot["_id"]))
                assert False, "expected SLOT_NOT_EMPTY"
            except AppError as exc:
                assert exc.code == "SLOT_NOT_EMPTY"

            empty = await seed_slot(db, business["_id"], hours_ahead=72)
            await availability_service.delete_slot(db, business["_id"], str(empty["_id"]))
            assert await db.availability_slots.find_one({"_id": empty["_id"]}) is None
        finally:
            await client.close()

    run(body())


def test_repeating_preview_and_idempotent_create():
    async def body():
        client, db = await fresh_db()
        try:
            business = await seed_business(db)
            await seed_service(db, business["_id"])
            from app.services import availability_service

            class Req:
                weekdays = ["mon", "wed"]
                start_time = "08:00"
                end_time = "12:00"
                slot_minutes = 120
                capacity = 1
                weeks = 2

            preview = await availability_service.repeating_preview(db, business, Req())
            assert preview["create"], "expected creatable slots"
            total_create = len(preview["create"])

            result = await availability_service.repeating_create(db, business, Req())
            assert result["created"] == total_create

            # Retrying must not duplicate — everything is now "exists"/conflict.
            second = await availability_service.repeating_create(db, business, Req())
            assert second["created"] == 0
        finally:
            await client.close()

    run(body())


def test_appointment_scoped_listing_with_customer():
    async def body():
        client, db = await fresh_db()
        try:
            business = await seed_business(db)
            await seed_service(db, business["_id"])
            slot = await seed_slot(db, business["_id"], hours_ahead=48)
            await _booking_test_body(db, business, booking_args(slot["_id"]))

            from app.services import appointment_service

            result = await appointment_service.list_scoped(db, business, "upcoming")
            assert len(result["appointments"]) == 1
            row = result["appointments"][0]
            assert row["customer_name"] == "John Smith"
            assert row["customer_phone"] == "+12145551234"
            assert row["issue"] == "AC blowing warm air"
            assert row["service_address"]["zip_code"] == "75201"
            assert row["source_label"] == "AI receptionist"

            counts = await appointment_service.scope_counts(db, business)
            assert counts["upcoming"] == 1 and counts["all"] == 1

            searched = await appointment_service.list_scoped(db, business, "all", search="555-1234")
            assert len(searched["appointments"]) == 1
            missed = await appointment_service.list_scoped(db, business, "all", search="nobody")
            assert missed["appointments"] == []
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


async def _seed_call(db, business_id, vapi_call_id, **fields):
    from app.core.time import utc_now

    doc = {
        "business_id": business_id,
        "vapi_call_id": vapi_call_id,
        "created_at": utc_now(),
        "outcome": "unknown",
        "summary_status": "ready",
    }
    doc.update(fields)
    result = await db.calls.insert_one(doc)
    return await db.calls.find_one({"_id": result.inserted_id})


def test_calls_processing_filter_and_date_bounds():
    async def body():
        client, db = await fresh_db()
        try:
            business = await seed_business(db)
            from datetime import timedelta

            from app.core.time import utc_now
            from app.repositories import calls

            now = utc_now()
            # Ready call — ended, summary delivered.
            await _seed_call(
                db, business["_id"], "c_ready",
                started_at=now - timedelta(hours=3), ended_at=now - timedelta(hours=3) + timedelta(minutes=4),
                outcome="appointment_booked",
            )
            # Finished but final details still pending.
            await _seed_call(
                db, business["_id"], "c_finishing",
                started_at=now - timedelta(hours=2), ended_at=now - timedelta(hours=2),
                summary_status="pending",
            )
            # Still on the line.
            await _seed_call(db, business["_id"], "c_live", started_at=now - timedelta(minutes=1))
            # Old call outside any near-term window.
            await _seed_call(
                db, business["_id"], "c_old",
                started_at=now - timedelta(days=40), ended_at=now - timedelta(days=40),
                outcome="information_only",
            )

            processing, _ = await calls.list_calls(db, business["_id"], None, "processing", 25)
            assert {d["vapi_call_id"] for d in processing} == {"c_finishing", "c_live"}

            booked, _ = await calls.list_calls(db, business["_id"], None, "appointment_booked", 25)
            assert {d["vapi_call_id"] for d in booked} == {"c_ready"}

            recent, _ = await calls.list_calls(
                db, business["_id"], None, None, 25, start_utc=now - timedelta(days=7)
            )
            assert {d["vapi_call_id"] for d in recent} == {"c_ready", "c_finishing", "c_live"}
        finally:
            await client.close()

    run(body())


def test_overview_period_metrics_reconcile_with_collections():
    async def body():
        client, db = await fresh_db()
        try:
            business = await seed_business(db)
            from datetime import timedelta

            from app.core.time import local_day_bounds, today_local, utc_now
            from app.services import dashboard_service

            now = utc_now()
            tz = business["timezone"]
            today = today_local(tz)
            today_start, _ = local_day_bounds(tz, today)
            yesterday_start, _ = local_day_bounds(tz, today - timedelta(days=1))

            # Today: one ended call linked to an appointment.
            today_call = await _seed_call(
                db, business["_id"], "ov_today",
                started_at=today_start + timedelta(hours=10),
                ended_at=today_start + timedelta(hours=10, minutes=5),
                outcome="appointment_booked",
            )
            # Yesterday: one ended unbooked call + one still-in-progress call.
            await _seed_call(
                db, business["_id"], "ov_yday",
                started_at=yesterday_start + timedelta(hours=9),
                ended_at=yesterday_start + timedelta(hours=9, minutes=3),
                outcome="information_only",
            )
            await _seed_call(db, business["_id"], "ov_live", started_at=yesterday_start + timedelta(hours=11))
            # 40 days ago: outside every period.
            await _seed_call(
                db, business["_id"], "ov_old",
                started_at=now - timedelta(days=40), ended_at=now - timedelta(days=40),
                outcome="information_only",
            )

            customer = await db.customers.insert_one(
                {"business_id": business["_id"], "name": "A", "phone": "+1", "created_at": now}
            )
            # Booked today, booked yesterday (created_at drives "booked" metrics).
            await db.appointments.insert_one(
                {
                    "business_id": business["_id"], "customer_id": customer.inserted_id,
                    "vapi_call_id": "ov_today", "start_at": now + timedelta(days=2),
                    "end_at": now + timedelta(days=2, hours=2), "status": "confirmed",
                    "created_at": today_start + timedelta(hours=11),
                }
            )
            await db.appointments.insert_one(
                {
                    "business_id": business["_id"], "customer_id": customer.inserted_id,
                    "start_at": now + timedelta(days=3),
                    "end_at": now + timedelta(days=3, hours=2), "status": "confirmed",
                    "created_at": yesterday_start + timedelta(hours=12),
                }
            )
            await db.calls.update_one(
                {"_id": today_call["_id"]}, {"$set": {"appointment_id": "appt_1"}}
            )

            today_view = await dashboard_service.overview(db, business, period="today")
            assert today_view["metrics"]["calls_answered"] == 1
            assert today_view["metrics"]["appointments_booked"] == 1
            assert today_view["metrics"]["booking_denominator"] == 1
            assert today_view["metrics"]["booking_numerator"] == 1
            assert today_view["meta"]["period"] == "today"

            week = await dashboard_service.overview(db, business, period="7d")
            assert week["metrics"]["calls_answered"] == 3  # includes the live call
            assert week["metrics"]["calls_completed"] == 2
            assert week["metrics"]["appointments_booked"] == 2
            assert week["metrics"]["booking_rate"] == 0.5

            # Metrics must reconcile with direct collection counts.
            _, today_end = local_day_bounds(tz, today)
            expected_booked = await db.appointments.count_documents(
                {"business_id": business["_id"], "created_at": {"$gte": today_start, "$lt": today_end}}
            )
            assert today_view["metrics"]["appointments_booked"] == expected_booked
        finally:
            await client.close()

    run(body())

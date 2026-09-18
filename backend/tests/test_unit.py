"""Pure-logic unit tests: no database required."""

import hashlib
import hmac
import time
from datetime import timedelta

import pytest

from app.auth.passwords import hash_password, verify_password
from app.auth.sessions import hash_session_token
from app.core.errors import AppError
from app.core.time import local_day_bounds, local_label, parse_instant, parse_local_date, to_local, today_local, utc_now
from app.integrations.vapi.auth import verify_vapi_signature
from app.integrations.vapi.messages import parse_server_message
from app.services.availability_service import check_service_area, normalize_zip
from app.services.booking_service import normalize_phone
from app.services.call_service import derive_outcome

BUSINESS = {
    "timezone": "America/Chicago",
    "service_zip_codes": ["75201", "75202", "75001"],
    "working_hours": {"mon": {"open": "08:00", "close": "18:00"}},
}


# --- ZIP / service area -------------------------------------------------

def test_zip_normalization():
    assert normalize_zip("75201") == "75201"
    assert normalize_zip(" 75201 ") == "75201"
    assert normalize_zip("752-01") == "75201"
    assert normalize_zip("7520") is None
    assert normalize_zip("752011") is None
    assert normalize_zip("abcde") is None
    assert normalize_zip("") is None


def test_service_area_check():
    ok, zc, err = check_service_area(BUSINESS, "75201")
    assert ok and zc == "75201" and err is None

    ok, zc, err = check_service_area(BUSINESS, "12345")
    assert not ok and err == "OUTSIDE_SERVICE_AREA"

    ok, zc, err = check_service_area(BUSINESS, "abc")
    assert not ok and err == "INVALID_ZIP_CODE"


# --- Phone normalization -------------------------------------------------

def test_phone_normalization():
    assert normalize_phone("(214) 555-1234") == "+12145551234"
    assert normalize_phone("214-555-1234") == "+12145551234"
    assert normalize_phone("+1 214 555 1234") == "+12145551234"
    assert normalize_phone("+12145551234") == "+12145551234"
    assert normalize_phone("555-1234") is None
    assert normalize_phone("") is None


# --- Timezone handling ----------------------------------------------------

def test_dst_spring_forward_day_is_23_hours():
    # March 8, 2026: US Central springs forward at 2 AM.
    from datetime import date

    start, end = local_day_bounds("America/Chicago", date(2026, 3, 8))
    assert (end - start) == timedelta(hours=23)


def test_dst_fall_back_day_is_25_hours():
    from datetime import date

    start, end = local_day_bounds("America/Chicago", date(2026, 11, 1))
    assert (end - start) == timedelta(hours=25)


def test_parse_local_date_and_label():
    assert parse_local_date("2026-09-18") is not None
    assert parse_local_date("next friday") is None
    assert parse_local_date("") is None
    start, end = local_day_bounds("America/Chicago", parse_local_date("2026-09-18"))
    assert "Sep" in local_label(start, start + timedelta(hours=2), "America/Chicago")


def test_parse_instant_variants():
    assert parse_instant("2026-09-18T15:00:00Z") is not None
    assert parse_instant(1758198000) is not None
    assert parse_instant("1758198000") is not None
    assert parse_instant(None) is None
    assert parse_instant("garbage") is None


def test_range_bounds_local_dates_use_business_timezone():
    from app.core.time import range_bounds

    start, end = range_bounds("America/Chicago", "2026-03-08", "2026-03-08")
    # Spring-forward day: the local date spans exactly 23 UTC hours.
    assert (end - start) == timedelta(hours=23)
    assert to_local(start, "America/Chicago").date().isoformat() == "2026-03-08"
    assert to_local(end, "America/Chicago").date().isoformat() == "2026-03-09"

    # Mixed: date `from`, instant `to`.
    start, end = range_bounds("America/Chicago", "2026-03-08", "2026-03-08T12:00:00Z")
    assert end == parse_instant("2026-03-08T12:00:00Z") + timedelta(microseconds=1)

    # Empty params yield no bounds.
    assert range_bounds("America/Chicago", None, None) == (None, None)


def test_range_bounds_instants_pass_through():
    from app.core.time import range_bounds

    start, end = range_bounds("America/Chicago", "2026-03-08T01:00:00Z", "2026-03-09T01:00:00Z")
    assert start == parse_instant("2026-03-08T01:00:00Z")
    assert end == parse_instant("2026-03-09T01:00:00Z") + timedelta(microseconds=1)


# --- Auth / sessions ------------------------------------------------------

def test_argon2id_password_verification():
    password_hash = hash_password("correct horse battery staple")
    assert password_hash.startswith("$argon2id$")
    assert verify_password("correct horse battery staple", password_hash)
    assert not verify_password("wrong", password_hash)


def test_session_token_hash_is_opaque():
    token = "opaque-demo-token-123"
    digest = hash_session_token(token)
    assert digest != token
    assert hash_session_token(token) == digest
    assert len(digest) == 64


# --- Vapi HMAC verification -------------------------------------------------

def _sign(body: bytes, secret: str, ts: str) -> str:
    return hmac.new(secret.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()


def test_vapi_signature_valid():
    body = b'{"message":{"type":"status-update"}}'
    ts = str(int(time.time()))
    sig = _sign(body, "secret123", ts)
    verify_vapi_signature(body, sig, ts, "secret123", 300)  # does not raise


def test_vapi_signature_rejects_bad_signature():
    with pytest.raises(AppError):
        verify_vapi_signature(b"body", "deadbeef", str(int(time.time())), "secret123", 300)


def test_vapi_signature_rejects_stale_timestamp():
    body = b"body"
    ts = str(int(time.time()) - 3600)
    sig = _sign(body, "secret123", ts)
    with pytest.raises(AppError):
        verify_vapi_signature(body, sig, ts, "secret123", 300)


def test_vapi_signature_rejects_missing_headers():
    with pytest.raises(AppError):
        verify_vapi_signature(b"body", None, None, "secret123", 300)


# --- Vapi message parsing ---------------------------------------------------

def test_parse_tool_calls_list_shape():
    payload = {
        "message": {
            "type": "tool-calls",
            "call": {"id": "call_1", "phoneNumberId": "pn_1"},
            "toolCallList": [
                {"id": "tc_1", "function": {"name": "check_service_area", "arguments": {"zip_code": "75201"}}}
            ],
        }
    }
    msg = parse_server_message(payload)
    assert msg.type == "tool-calls"
    assert msg.call_id == "call_1"
    assert msg.phone_number_id == "pn_1"
    assert msg.tool_calls[0].name == "check_service_area"
    assert msg.tool_calls[0].arguments == {"zip_code": "75201"}


def test_parse_tool_calls_alt_shape_and_string_args():
    payload = {
        "message": {
            "type": "tool-calls",
            "call": {"id": "call_2", "assistantId": "asst_1"},
            "toolCalls": [
                {"id": "tc_2", "function": {"name": "get_business_info", "arguments": "{}"}}
            ],
        }
    }
    msg = parse_server_message(payload)
    assert msg.assistant_id == "asst_1"
    assert msg.tool_calls[0].arguments == {}


def test_parse_end_of_call_report():
    payload = {
        "message": {
            "type": "end-of-call-report",
            "call": {
                "id": "call_3",
                "phoneNumberId": "pn_1",
                "customer": {"number": "+12145551234"},
                "startedAt": "2026-09-17T14:00:00Z",
                "endedAt": "2026-09-17T14:03:00Z",
                "endedReason": "customer-ended-call",
            },
            "artifact": {"transcript": "hello", "structuredOutputs": {"so_1": {"summary": "s"}}},
        }
    }
    msg = parse_server_message(payload)
    assert msg.call_id == "call_3"
    assert msg.caller_phone == "+12145551234"
    assert msg.artifact["transcript"] == "hello"


def test_parse_current_status_update_top_level_fields():
    """Current Vapi status events expose `status` at the message level."""
    payload = {
        "message": {
            "type": "status-update",
            "status": "in-progress",
            "startedAt": "2026-09-17T14:00:00.000Z",
            "call": {"id": "call_4", "phoneNumberId": "pn_1", "customer": {"number": "+12145550000"}},
        }
    }
    msg = parse_server_message(payload)
    assert msg.status == "in-progress"
    assert msg.started_at is not None and msg.started_at.isoformat().startswith("2026-09-17T14:00")
    assert msg.ended_at is None


def test_parse_current_end_of_call_message_level_fields():
    """Current production shape: lifecycle fields + {name, result} structured output."""
    payload = {
        "message": {
            "type": "end-of-call-report",
            "status": "ended",
            "startedAt": "2026-09-17T14:00:00Z",
            "endedAt": "2026-09-17T14:03:30Z",
            "endedReason": "customer-ended-call",
            "call": {"id": "call_5", "phoneNumberId": "pn_1"},
            "artifact": {
                "transcript": "bot: hi\nuser: hello",
                "messages": [
                    {"role": "bot", "message": "hi"},
                    {"role": "user", "message": "hello"},
                ],
                "structuredOutputs": {
                    "so_1": {
                        "name": "call_analysis",
                        "result": {"summary": "Asked about hours.", "primary_intent": "general_question"},
                    }
                },
            },
        }
    }
    msg = parse_server_message(payload)
    assert msg.status == "ended"
    assert msg.started_at is not None
    assert msg.ended_at is not None
    assert (msg.ended_at - msg.started_at).total_seconds() == 210
    assert msg.ended_reason == "customer-ended-call"
    assert msg.transcript == "bot: hi\nuser: hello"
    assert msg.messages[1]["message"] == "hello"
    assert msg.structured_output == {"summary": "Asked about hours.", "primary_intent": "general_question"}


def test_parse_structured_output_legacy_unwrapped():
    payload = {
        "message": {
            "type": "end-of-call-report",
            "call": {"id": "call_6"},
            "artifact": {"structuredOutputs": {"so_1": {"summary": "direct"}}},
        }
    }
    msg = parse_server_message(payload)
    assert msg.structured_output == {"summary": "direct"}


def test_message_from_remote_call_normalizes():
    from app.integrations.vapi.messages import message_from_remote_call

    remote = {
        "id": "call_7",
        "status": "ended",
        "startedAt": "2026-09-17T14:00:00Z",
        "endedAt": "2026-09-17T14:05:00Z",
        "endedReason": "assistant-ended-call",
        "artifact": {
            "transcript": "bot: bye",
            "structuredOutputs": {"x": {"name": "s", "result": {"summary": "done"}}},
        },
    }
    msg = message_from_remote_call(remote)
    assert msg.call_id == "call_7"
    assert msg.status == "ended"
    assert msg.ended_reason == "assistant-ended-call"
    assert msg.structured_output == {"summary": "done"}


# --- Availability helpers ---------------------------------------------------

def test_local_window_to_utc_uses_business_timezone():
    from app.services.availability_service import local_window_to_utc

    # September: America/Chicago is UTC-5. 9 AM Central must be 14:00 UTC no
    # matter which timezone the caller's browser runs in.
    start, end = local_window_to_utc("America/Chicago", "2026-09-18", "09:00", "11:00")
    assert start.isoformat() == "2026-09-18T14:00:00+00:00"
    assert end.isoformat() == "2026-09-18T16:00:00+00:00"


def test_slot_state_labels():
    from app.services.availability_service import slot_state

    assert slot_state({"enabled": True, "booked_count": 0, "capacity": 1}) == "open"
    assert slot_state({"enabled": True, "booked_count": 1, "capacity": 1}) == "full"
    assert slot_state({"enabled": False, "booked_count": 0, "capacity": 1}) == "closed"
    assert slot_state({"enabled": False, "booked_count": 1, "capacity": 1}) == "closed"


# --- Outcome derivation -------------------------------------------------------

def test_outcome_appointment_booked():
    assert derive_outcome({"appointment_id": "x"}) == "appointment_booked"


def test_outcome_safety_redirect():
    doc = {"structured_output": {"primary_intent": "emergency"}, "ended_at": utc_now()}
    assert derive_outcome(doc) == "safety_redirect"
    doc = {"transcript": "I smell gas in the house", "ended_at": utc_now()}
    assert derive_outcome(doc) == "safety_redirect"


def test_outcome_unsupported_area():
    doc = {"context": {"outside_service_area": True}, "ended_at": utc_now()}
    assert derive_outcome(doc) == "unsupported_service_area"


def test_outcome_information_only():
    doc = {"ended_at": utc_now()}
    assert derive_outcome(doc) == "information_only"


def test_outcome_unknown_in_progress():
    assert derive_outcome({}) == "unknown"


def test_outcome_caller_disconnected():
    doc = {"context": {"requested_booking": True}, "ended_reason": "customer-ended-call", "ended_at": utc_now()}
    assert derive_outcome(doc) == "caller_disconnected"

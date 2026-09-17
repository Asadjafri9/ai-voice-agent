"""HTTP-level tests: auth guard, Vapi signature enforcement, tool-call contract.

Skipped when MONGODB_URI is not configured; runs against ai_voice_agent_test.
"""

import hashlib
import hmac
import json
import time

import pytest
from fastapi.testclient import TestClient

from tests.conftest import fresh_db, requires_mongo, run, seed_business, seed_service, seed_slot

pytestmark = requires_mongo

PREFIX = "/api/v1"


def _client():
    from app.main import app

    return TestClient(app)


def _sign(body: bytes, secret: str, ts: str) -> str:
    return hmac.new(secret.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()


def _signed_headers(body: bytes, secret: str) -> dict:
    ts = str(int(time.time()))
    return {
        "x-vapi-signature": _sign(body, secret, ts),
        "x-vapi-timestamp": ts,
        "Content-Type": "application/json",
    }


def test_health_endpoints():
    with _client() as http:
        response = http.get(f"{PREFIX}/health/live")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"


def test_unauthenticated_admin_request_401():
    with _client() as http:
        response = http.get(f"{PREFIX}/business")
        assert response.status_code == 401
        assert response.json()["success"] is False
        assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_unsigned_vapi_request_401():
    with _client() as http:
        response = http.post(
            f"{PREFIX}/integrations/vapi/server",
            json={"message": {"type": "status-update", "call": {"id": "x"}}},
        )
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "INVALID_SIGNATURE"


def test_stale_signed_vapi_request_401():
    from app.core.config import get_settings

    settings = get_settings()
    body = json.dumps({"message": {"type": "status-update", "call": {"id": "x"}}}).encode()
    ts = str(int(time.time()) - 3600)
    headers = {"x-vapi-signature": _sign(body, settings.vapi_hmac_secret, ts), "x-vapi-timestamp": ts}
    with _client() as http:
        response = http.post(f"{PREFIX}/integrations/vapi/server", content=body, headers=headers)
        assert response.status_code == 401


def test_signed_tool_call_end_to_end():
    async def seed():
        client, db = await fresh_db()
        business = await seed_business(db)
        await seed_service(db, business["_id"])
        slot = await seed_slot(db, business["_id"], hours_ahead=48)
        return client, db, business, slot

    client, db, business, slot = run(seed())
    try:
        from app.core.config import get_settings

        settings = get_settings()
        payload = {
            "message": {
                "type": "tool-calls",
                "call": {"id": "call_http", "phoneNumberId": "pn_test"},
                "toolCallList": [
                    {"id": "tc_1", "function": {"name": "check_service_area", "arguments": {"zip_code": "75201"}}},
                    {"id": "tc_2", "function": {"name": "get_business_info", "arguments": {}}},
                ],
            }
        }
        body = json.dumps(payload).encode()
        with _client() as http:
            response = http.post(
                f"{PREFIX}/integrations/vapi/server",
                content=body,
                headers=_signed_headers(body, settings.vapi_hmac_secret),
            )
        assert response.status_code == 200
        results = {r["toolCallId"]: r["result"] for r in response.json()["results"]}
        assert results["tc_1"]["success"] is True
        assert results["tc_1"]["in_service_area"] is True
        assert results["tc_2"]["success"] is True
        assert results["tc_2"]["business"]["name"] == "CoolAir Heating & Cooling"
    finally:
        run(client.close())


def test_signed_tool_call_booking_end_to_end():
    async def seed():
        client, db = await fresh_db()
        business = await seed_business(db)
        await seed_service(db, business["_id"])
        slot = await seed_slot(db, business["_id"], hours_ahead=48)
        return client, db, business, slot

    client, db, business, slot = run(seed())
    try:
        from app.core.config import get_settings

        settings = get_settings()
        payload = {
            "message": {
                "type": "tool-calls",
                "call": {"id": "call_http_book", "phoneNumberId": "pn_test"},
                "toolCallList": [
                    {
                        "id": "tc_book",
                        "function": {
                            "name": "book_appointment",
                            "arguments": {
                                "customer_name": "Jane Doe",
                                "phone": "2145558899",
                                "street_address": "55 Oak Lane",
                                "city": "Dallas",
                                "state": "TX",
                                "zip_code": "75201",
                                "service_slug": "ac_repair",
                                "issue": "Not cooling",
                                "slot_id": str(slot["_id"]),
                                "customer_confirmed": True,
                            },
                        },
                    }
                ],
            }
        }
        body = json.dumps(payload).encode()
        with _client() as http:
            response = http.post(
                f"{PREFIX}/integrations/vapi/server",
                content=body,
                headers=_signed_headers(body, settings.vapi_hmac_secret),
            )
        assert response.status_code == 200
        result = response.json()["results"][0]["result"]
        assert result["success"] is True
        assert result["appointment"]["status"] == "confirmed"

        count = run(db.appointments.count_documents({"business_id": business["_id"]}))
        assert count == 1
    finally:
        run(client.close())


def test_admin_login_me_logout_flow():
    async def seed():
        client, db = await fresh_db()
        from app.auth.passwords import hash_password
        from app.core.time import utc_now

        business = await seed_business(db)
        await db.admin_users.insert_one(
            {
                "email": "owner@coolair.demo",
                "password_hash": hash_password("test-password-123"),
                "business_id": business["_id"],
                "role": "admin",
                "active": True,
                "created_at": utc_now(),
            }
        )
        return client, db

    client, db = run(seed())
    try:
        with _client() as http:
            bad = http.post(f"{PREFIX}/auth/login", json={"email": "owner@coolair.demo", "password": "wrong"})
            assert bad.status_code == 401

            ok = http.post(f"{PREFIX}/auth/login", json={"email": "owner@coolair.demo", "password": "test-password-123"})
            assert ok.status_code == 200

            me = http.get(f"{PREFIX}/auth/me")
            assert me.status_code == 200
            assert me.json()["business_name"] == "CoolAir Heating & Cooling"

            out = http.post(f"{PREFIX}/auth/logout")
            assert out.status_code == 200
            assert http.get(f"{PREFIX}/auth/me").status_code == 401
    finally:
        run(client.close())


def test_tenant_isolation_across_businesses():
    """Admin for business A cannot read business B's data."""
    async def seed():
        client, db = await fresh_db()
        from app.auth.passwords import hash_password
        from app.auth.sessions import create_session
        from app.core.time import utc_now

        business_a = await seed_business(db)
        business_b = await seed_business(db, slug="rival-co", voice={"vapi_assistant_id": "x", "vapi_phone_number_id": "y"})
        await db.admin_users.insert_one(
            {
                "email": "a@example.com",
                "password_hash": hash_password("pw"),
                "business_id": business_a["_id"],
                "role": "admin",
                "active": True,
            }
        )
        admin = await db.admin_users.find_one({"email": "a@example.com"})
        token = await create_session(db, admin)
        # Seed an appointment + customer under business B.
        await db.appointments.insert_one(
            {
                "business_id": business_b["_id"],
                "customer_id": business_b["_id"],
                "service_id": business_b["_id"],
                "service_slug": "ac_repair",
                "slot_id": business_b["_id"],
                "start_at": utc_now(),
                "end_at": utc_now(),
                "status": "confirmed",
                "source": "admin",
            }
        )
        return client, db, token, business_a

    client, db, token, business_a = run(seed())
    try:
        with _client() as http:
            http.cookies.set("ai_voice_session", token)
            response = http.get(f"{PREFIX}/appointments")
            assert response.status_code == 200
            assert response.json()["appointments"] == []
    finally:
        run(client.close())

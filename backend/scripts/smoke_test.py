"""Production smoke test: verifies the deployed demo end to end.

Usage:
    python scripts/smoke_test.py --base-url https://ai-voice-agent-api.onrender.com \
        --email owner@coolair.demo --password <password>

Checks:
    1. /health/live and /health/ready respond on the public URL.
    2. The Vapi endpoint rejects unsigned and badly-signed requests.
    3. Admin login sets a session cookie and /auth/me resolves the business.
    4. Business, services, availability, dashboard summary load for the tenant.
    5. A signed Vapi tool-calls envelope reaches the tools layer.
    6. Admin logout invalidates the session.
"""

import argparse
import hashlib
import hmac
import json
import sys
import time

import httpx

PASS = "PASS"
FAIL = "FAIL"
results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))
    print(f"[{PASS if ok else FAIL}] {name}{(' - ' + detail) if detail else ''}")


def signed_headers(secret: str, body: bytes) -> dict:
    timestamp = str(int(time.time()))
    signature = hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    return {
        "Content-Type": "application/json",
        "x-vapi-signature": signature,
        "x-vapi-timestamp": timestamp,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True, help="Backend base URL, e.g. https://x.onrender.com")
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--hmac-secret", default="", help="VAPI_HMAC_SECRET for the signed tool-call check")
    args = parser.parse_args()

    base = args.base_url.rstrip("/")
    api = f"{base}/api/v1"

    with httpx.Client(timeout=20) as client:
        live = client.get(f"{api}/health/live")
        ready = client.get(f"{api}/health/ready")
        check("health/live", live.status_code == 200)
        check("health/ready", ready.status_code == 200)

        unsigned = client.post(f"{api}/integrations/vapi/server", json={})
        check("vapi rejects unsigned", unsigned.status_code in (401, 403), f"got {unsigned.status_code}")

        bad = client.post(
            f"{api}/integrations/vapi/server",
            content=b'{"message":{"type":"tool-calls"}}',
            headers={"x-vapi-signature": "deadbeef", "x-vapi-timestamp": str(int(time.time()))},
        )
        check("vapi rejects bad signature", bad.status_code in (401, 403), f"got {bad.status_code}")

        login = client.post(f"{api}/auth/login", json={"email": args.email, "password": args.password})
        check("admin login", login.status_code == 200 and login.json().get("success"), f"got {login.status_code}")
        if login.status_code != 200:
            print("\nLogin failed; remaining checks skipped.")
            return 1

        me = client.get(f"{api}/auth/me")
        check("auth/me", me.status_code == 200 and "business_id" in me.json(), me.json().get("business_name", ""))

        business = client.get(f"{api}/business")
        check("business loads", business.status_code == 200)

        services = client.get(f"{api}/services")
        svc_ok = services.status_code == 200 and len(services.json().get("services", [])) > 0
        check("services seeded", svc_ok, f"{len(services.json().get('services', []))} services")

        slots = client.get(f"{api}/availability")
        slot_ok = slots.status_code == 200 and len(slots.json().get("slots", [])) > 0
        check("availability seeded", slot_ok, f"{len(slots.json().get('slots', []))} slots")

        summary = client.get(f"{api}/dashboard/summary")
        check("dashboard summary", summary.status_code == 200 and "calls_today" in summary.json())

        if args.hmac_secret:
            payload = {
                "message": {
                    "type": "tool-calls",
                    "call": {"id": "smoke_test_call", "phoneNumberId": "pn_smoke"},
                    "toolCallList": [
                        {"id": "tc_smoke", "function": {"name": "check_service_area", "arguments": {"zip_code": "75201"}}}
                    ],
                }
            }
            body = json.dumps(payload).encode()
            tool = client.post(f"{api}/integrations/vapi/server", content=body, headers=signed_headers(args.hmac_secret, body))
            results_list = tool.json().get("results", []) if tool.status_code == 200 else []
            reached = tool.status_code == 200 and len(results_list) == 1 and "result" in results_list[0]
            # TENANT_UNRESOLVED still proves the signature was accepted; it is
            # expected until vapi_setup links a real phone number ID.
            sig_ok_unlinked = tool.status_code == 401 and tool.json().get("error", {}).get("code") == "TENANT_UNRESOLVED"
            check(
                "signed tool call passes HMAC auth",
                reached or sig_ok_unlinked,
                "reached tools" if reached else ("signature accepted, tenant unlinked" if sig_ok_unlinked else f"got {tool.status_code}"),
            )

        logout = client.post(f"{api}/auth/logout")
        check("logout", logout.status_code == 200)
        me_after = client.get(f"{api}/auth/me")
        check("session revoked", me_after.status_code == 401)

    failed = [name for name, ok, _ in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    if failed:
        print("Failed:", ", ".join(failed))
        return 1
    print("Smoke test passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Provision the saved Vapi assistant, tools, structured output, and phone number.

Usage:
    python scripts/vapi_setup.py --server-url https://your-render-url.onrender.com/api/v1/integrations/vapi/server

Writes resulting IDs to docs/vapi-config.json and links them on the business
record so tenant resolution works for live calls.
"""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import httpx

from app.core.config import get_settings
from app.db.client import close, connect, get_database
from app.integrations.vapi.prompts import GREETING, SYSTEM_PROMPT

VAPI = "https://api.vapi.ai"
CREDENTIAL_NAME = "CoolAir HMAC"

TOOLS = [
    {
        "name": "get_business_info",
        "description": "Get business hours, services, service area, and answers to general questions about CoolAir Heating & Cooling.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "check_service_area",
        "description": "Check whether a five-digit ZIP code is inside CoolAir's service area. Always call before promising service or booking.",
        "parameters": {
            "type": "object",
            "properties": {"zip_code": {"type": "string", "description": "Five-digit service ZIP code"}},
            "required": ["zip_code"],
        },
    },
    {
        "name": "get_available_slots",
        "description": "Get real available appointment windows for a service on a preferred date. Call again whenever the caller changes the date.",
        "parameters": {
            "type": "object",
            "properties": {
                "service_slug": {
                    "type": "string",
                    "enum": ["ac_repair", "heating_repair", "hvac_maintenance", "replacement_estimate"],
                    "description": "Service identifier",
                },
                "preferred_date": {
                    "type": "string",
                    "description": "ISO date YYYY-MM-DD in the business timezone. Omit to get the soonest available times.",
                },
            },
            "required": ["service_slug"],
        },
    },
    {
        "name": "book_appointment",
        "description": "Book an appointment after the caller explicitly confirms. Call exactly once per call.",
        "parameters": {
            "type": "object",
            "properties": {
                "customer_name": {"type": "string"},
                "phone": {"type": "string", "description": "Callback phone in E.164 format when possible"},
                "street_address": {"type": "string"},
                "city": {"type": "string"},
                "state": {"type": "string"},
                "zip_code": {"type": "string"},
                "service_slug": {"type": "string", "enum": ["ac_repair", "heating_repair", "hvac_maintenance", "replacement_estimate"]},
                "issue": {"type": "string", "description": "Short issue description in the caller's words"},
                "slot_id": {"type": "string", "description": "slot_id returned by get_available_slots"},
                "customer_confirmed": {"type": "boolean", "description": "True only after the caller explicitly confirms"},
            },
            "required": ["customer_name", "phone", "street_address", "city", "state", "zip_code", "service_slug", "issue", "slot_id", "customer_confirmed"],
        },
    },
]

STRUCTURED_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string", "description": "Two-to-three sentence summary of the call"},
        "primary_intent": {
            "type": "string",
            "description": "Primary caller intent",
            "enum": ["ac_repair", "heating_repair", "hvac_maintenance", "replacement_estimate", "general_question", "emergency", "safety_redirect", "other"],
        },
        "caller_name": {"type": "string", "description": "Caller name if stated"},
        "service_zip": {"type": "string", "description": "Five-digit service ZIP if stated"},
        "issue": {"type": "string", "description": "Issue description if stated"},
        "requested_booking": {"type": "boolean", "description": "Whether the caller asked to book an appointment"},
    },
    "required": ["summary", "primary_intent", "requested_booking"],
}


def headers(api_key: str) -> dict:
    return {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}


async def find_or_create_credential(client: httpx.AsyncClient, api_key: str, secret: str) -> str:
    response = await client.get(f"{VAPI}/credential", headers=headers(api_key))
    response.raise_for_status()
    for cred in response.json():
        if cred.get("name") == CREDENTIAL_NAME and cred.get("provider") == "custom-credential":
            print(f"credential: reusing {cred['id']}")
            return cred["id"]
    response = await client.post(
        f"{VAPI}/credential",
        headers=headers(api_key),
        json={
            "provider": "custom-credential",
            "name": CREDENTIAL_NAME,
            "authenticationPlan": {
                "type": "hmac",
                "secretKey": secret,
                "algorithm": "sha256",
                "signatureHeader": "x-vapi-signature",
                "timestampHeader": "x-vapi-timestamp",
                "includeTimestamp": True,
                "payloadFormat": "{timestamp}.{body}",
                "signatureEncoding": "hex",
            },
        },
    )
    response.raise_for_status()
    cred = response.json()
    print(f"credential: created {cred['id']}")
    return cred["id"]


async def create_tool(client: httpx.AsyncClient, api_key: str, spec: dict, server_url: str, credential_id: str) -> str:
    response = await client.post(
        f"{VAPI}/tool",
        headers=headers(api_key),
        json={
            "type": "function",
            "function": spec,
            "server": {"url": server_url, "credentialId": credential_id},
        },
    )
    if response.status_code >= 400:
        print(f"tool {spec['name']} failed: {response.status_code} {response.text[:300]}")
        response.raise_for_status()
    tool = response.json()
    print(f"tool: {spec['name']} -> {tool['id']}")
    return tool["id"]


async def create_structured_output(client: httpx.AsyncClient, api_key: str) -> str:
    response = await client.post(
        f"{VAPI}/structured-output",
        headers=headers(api_key),
        json={
            "name": "CoolAir Call Summary",
            "type": "ai",
            "description": "Call summary and extracted metadata for the CoolAir dashboard",
            "schema": STRUCTURED_OUTPUT_SCHEMA,
        },
    )
    if response.status_code >= 400:
        print(f"structured-output failed: {response.status_code} {response.text[:400]}")
        response.raise_for_status()
    output = response.json()
    print(f"structured-output: {output['id']}")
    return output["id"]


async def create_assistant(client: httpx.AsyncClient, api_key: str, tool_ids: list[str], structured_output_id: str, server_url: str, credential_id: str) -> str:
    response = await client.post(
        f"{VAPI}/assistant",
        headers=headers(api_key),
        json={
            "name": "Emily - CoolAir Receptionist",
            "firstMessage": GREETING,
            "model": {
                "provider": "openai",
                "model": "gpt-4o-mini",
                "messages": [{"role": "system", "content": SYSTEM_PROMPT}],
                "toolIds": tool_ids,
                "temperature": 0.3,
                "maxTokens": 250,
            },
            "voice": {"provider": "openai", "voiceId": "nova"},
            "transcriber": {"provider": "deepgram", "model": "nova-3", "language": "en"},
            "server": {"url": server_url, "credentialId": credential_id},
            "artifactPlan": {"structuredOutputIds": [structured_output_id]},
            "recordingEnabled": False,
            "endCallMessage": "Thanks for calling CoolAir Heating & Cooling. Goodbye.",
            "maxDurationSeconds": 900,
        },
    )
    if response.status_code >= 400:
        print(f"assistant failed: {response.status_code} {response.text[:500]}")
        response.raise_for_status()
    assistant = response.json()
    print(f"assistant: {assistant['id']}")
    return assistant["id"]


async def create_phone_number(client: httpx.AsyncClient, api_key: str, server_url: str, credential_id: str, assistant_id: str, area_code: str) -> str | None:
    response = await client.post(
        f"{VAPI}/phone-number",
        headers=headers(api_key),
        json={
            "provider": "vapi",
            "assistantId": assistant_id,
            "numberDesiredAreaCode": area_code,
            "server": {"url": server_url, "credentialId": credential_id},
        },
    )
    if response.status_code >= 400:
        print(f"phone-number failed: {response.status_code} {response.text[:500]}")
        print("Create or import a number in the Vapi dashboard, then set voice.vapi_phone_number_id on the business.")
        return None
    number = response.json()
    print(f"phone-number: {number.get('number')} ({number['id']})")
    return number["id"]


async def link_business(assistant_id: str, phone_number_id: str | None) -> None:
    await connect()
    db = get_database()
    update = {
        "voice.vapi_assistant_id": assistant_id,
        "voice.sync_status": "synced",
    }
    if phone_number_id:
        update["voice.vapi_phone_number_id"] = phone_number_id
    await db.businesses.update_one({"slug": "coolair"}, {"$set": update})
    await close()
    print("business voice config updated")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--server-url", required=True, help="Full public URL of /api/v1/integrations/vapi/server")
    parser.add_argument("--area-code", default="214", help="Desired US area code for the Vapi number")
    parser.add_argument("--skip-phone", action="store_true", help="Do not provision a new Vapi number")
    args = parser.parse_args()

    settings = get_settings()
    if not settings.vapi_api_key:
        print("VAPI_API_KEY is not configured")
        sys.exit(1)
    if not settings.vapi_hmac_secret:
        print("VAPI_HMAC_SECRET is not configured")
        sys.exit(1)

    async with httpx.AsyncClient(timeout=30) as client:
        credential_id = await find_or_create_credential(client, settings.vapi_api_key, settings.vapi_hmac_secret)
        tool_ids = [await create_tool(client, settings.vapi_api_key, spec, args.server_url, credential_id) for spec in TOOLS]
        structured_output_id = await create_structured_output(client, settings.vapi_api_key)
        assistant_id = await create_assistant(client, settings.vapi_api_key, tool_ids, structured_output_id, args.server_url, credential_id)
        phone_number_id = None
        if not args.skip_phone:
            phone_number_id = await create_phone_number(client, settings.vapi_api_key, args.server_url, credential_id, assistant_id, args.area_code)

    await link_business(assistant_id, phone_number_id)

    config = {
        "credential_id": credential_id,
        "tool_ids": tool_ids,
        "structured_output_id": structured_output_id,
        "assistant_id": assistant_id,
        "phone_number_id": phone_number_id,
        "server_url": args.server_url,
    }
    out = Path(__file__).resolve().parents[2] / "docs" / "vapi-config.json"
    out.write_text(json.dumps(config, indent=2))
    print(f"wrote {out}")


if __name__ == "__main__":
    asyncio.run(main())

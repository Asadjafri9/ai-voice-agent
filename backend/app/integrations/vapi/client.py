"""Minimal httpx client for the Vapi REST API (assistant sync, reconciliation fetches)."""

from __future__ import annotations

import httpx

from app.core.config import get_settings

VAPI_BASE_URL = "https://api.vapi.ai"


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {get_settings().vapi_api_key}",
        "Content-Type": "application/json",
    }


async def patch_assistant(assistant_id: str, payload: dict) -> dict:
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.patch(
            f"{VAPI_BASE_URL}/assistant/{assistant_id}", headers=_headers(), json=payload
        )
    response.raise_for_status()
    return response.json()


async def get_call(call_id: str) -> dict:
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.get(f"{VAPI_BASE_URL}/call/{call_id}", headers=_headers())
    response.raise_for_status()
    return response.json()


async def create_resource(path: str, payload: dict) -> dict:
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(f"{VAPI_BASE_URL}{path}", headers=_headers(), json=payload)
    response.raise_for_status()
    return response.json()

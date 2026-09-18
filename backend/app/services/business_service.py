"""Business settings and Vapi assistant synchronization."""

import logging

import httpx
from pymongo.asynchronous.database import AsyncDatabase

from app.core.errors import AppError, service_unavailable
from app.integrations.vapi.client import patch_assistant
from app.repositories import businesses

logger = logging.getLogger("app.business")


async def patch_business(db: AsyncDatabase, business: dict, patch: dict) -> dict:
    update: dict = {}
    if patch.get("name") is not None:
        update["name"] = patch["name"]
    if patch.get("phone") is not None:
        update["phone"] = patch["phone"]
    if patch.get("email") is not None:
        update["email"] = patch["email"]
    if patch.get("service_zip_codes") is not None:
        update["service_zip_codes"] = patch["service_zip_codes"]
    if patch.get("working_hours") is not None:
        update["working_hours"] = patch["working_hours"]
    if patch.get("faq") is not None:
        update["faq"] = patch["faq"]
    if not update:
        return business
    return await businesses.update(db, business["_id"], update)


async def patch_voice(db: AsyncDatabase, business: dict, assistant_name: str | None, greeting: str | None) -> dict:
    """Push assistant name/greeting to the saved Vapi assistant, then persist.

    On failure, voice.sync_status is set to 'error' and a clear admin error is
    returned so Settings never shows a greeting the live assistant is not using.
    """
    assistant_id = (business.get("voice") or {}).get("vapi_assistant_id")
    if not assistant_id:
        raise AppError(
            "VOICE_NOT_CONFIGURED",
            "No Vapi assistant is linked to this business yet.",
            http_status=409,
        )

    vapi_patch: dict = {}
    ai_settings: dict = {}
    if assistant_name is not None:
        vapi_patch["name"] = assistant_name
        ai_settings["ai_settings.assistant_name"] = assistant_name
    if greeting is not None:
        vapi_patch["firstMessage"] = greeting
        ai_settings["ai_settings.greeting"] = greeting

    if vapi_patch:
        try:
            await patch_assistant(assistant_id, vapi_patch)
        except (httpx.HTTPError, httpx.TimeoutException) as exc:
            await businesses.set_voice_sync(db, business["_id"], "error")
            logger.error("vapi assistant sync failed", extra={"error_code": "VAPI_SYNC_FAILED"})
            raise service_unavailable("Could not update the live assistant. Changes were not applied.") from exc

    await businesses.set_voice_sync(db, business["_id"], "synced", extra=ai_settings)
    return await businesses.get_by_id(db, business["_id"])

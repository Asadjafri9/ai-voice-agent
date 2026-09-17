"""Model-facing tool execution.

Trusted identifiers (business_id, vapi_call_id) come from the authenticated Vapi
envelope — never from tool arguments. Every result is a structured dict the
endpoint wraps into the provider's `results` response shape.
"""

import logging
from datetime import timedelta

from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

from app.core.errors import AppError
from app.core.time import to_local, utc_now
from app.repositories import calls, services_repo
from app.services import availability_service, booking_service
from app.services.booking_service import ToolFailure

logger = logging.getLogger("app.tools")


def _failure(code: str, message: str, retryable: bool = False) -> dict:
    return {"success": False, "error": {"code": code, "message": message, "retryable": retryable}}


async def _get_business_info(db: AsyncDatabase, business: dict) -> dict:
    tz = business["timezone"]
    now_local = to_local(utc_now(), tz)
    weekday = now_local.strftime("%a").lower()[:3]
    hours = business.get("working_hours") or {}
    today_hours = hours.get(weekday)
    services = await services_repo.list_active(db, business["_id"])
    return {
        "success": True,
        "business": {
            "name": business["name"],
            "city": business.get("address", {}).get("city"),
            "state": business.get("address", {}).get("state"),
            "timezone": tz,
            "current_local_time": now_local.strftime("%Y-%m-%d %H:%M"),
            "today": now_local.strftime("%A"),
            "today_hours": (
                f"{today_hours['open']} to {today_hours['close']}" if today_hours else "Closed today"
            ),
            "weekly_hours": {
                day: (f"{value['open']} to {value['close']}" if value else "Closed")
                for day, value in hours.items()
            },
            "services": [
                {"slug": s["slug"], "name": s["name"], "description": s.get("description", "")}
                for s in services
            ],
            "service_area": {
                "city": business.get("address", {}).get("city"),
                "state": business.get("address", {}).get("state"),
                "note": "Verify the caller's ZIP code with check_service_area before promising service.",
            },
            "faq": business.get("faq") or [],
        },
    }


async def _check_service_area(db: AsyncDatabase, business: dict, call_id: str, args: dict) -> dict:
    allowed, normalized, error = availability_service.check_service_area(business, str(args.get("zip_code", "")))
    if not allowed and error == "OUTSIDE_SERVICE_AREA":
        try:
            await calls.merge_flags(db, business["_id"], call_id, {"outside_service_area": True})
        except PyMongoError:
            pass
    if not allowed:
        message = (
            "Please provide a five-digit ZIP code."
            if error == "INVALID_ZIP_CODE"
            else "That ZIP code is outside CoolAir's service area."
        )
        return _failure(error, message)
    return {"success": True, "zip_code": normalized, "in_service_area": True}


async def _get_available_slots(db: AsyncDatabase, business: dict, call_id: str, args: dict) -> dict:
    try:
        found = await availability_service.get_available_slots(
            db,
            business,
            str(args.get("service_slug", "")),
            str(args.get("preferred_date", "")),
            limit=5,
        )
    except AppError as exc:
        return _failure(exc.code, exc.message, exc.retryable)
    if not found:
        try:
            await calls.merge_flags(db, business["_id"], call_id, {"no_slots": True})
        except PyMongoError:
            pass
        return {
            "success": True,
            "slots": [],
            "message": "No open appointment times on that date. Offer a different day.",
        }
    return {"success": True, "slots": found[:5]}


async def _book_appointment(db: AsyncDatabase, business: dict, call_id: str, args: dict) -> dict:
    try:
        return await booking_service.book_appointment(db, business, call_id, args)
    except ToolFailure as exc:
        try:
            await calls.merge_flags(db, business["_id"], call_id, {"booking_failed": True})
        except PyMongoError:
            pass
        return _failure(exc.code, exc.message, exc.retryable)
    except AppError as exc:
        try:
            await calls.merge_flags(db, business["_id"], call_id, {"booking_failed": True})
        except PyMongoError:
            pass
        return _failure(exc.code, exc.message, exc.retryable)


_DISPATCH = {
    "get_business_info": _get_business_info,
    "check_service_area": _check_service_area,
    "get_available_slots": _get_available_slots,
    "book_appointment": _book_appointment,
}


async def execute_tool(db: AsyncDatabase, business: dict, call_id: str, name: str, arguments: dict) -> dict:
    handler = _DISPATCH.get(name)
    if handler is None:
        logger.warning("unknown tool requested", extra={"tool": name, "vapi_call_id": call_id})
        return _failure("UNKNOWN_TOOL", "That action is not available.")
    try:
        if name == "get_business_info":
            return await handler(db, business)
        return await handler(db, business, call_id, arguments or {})
    except PyMongoError:
        logger.error("tool datastore failure", extra={"tool": name, "vapi_call_id": call_id})
        return _failure("SERVICE_UNAVAILABLE", "The scheduling system is temporarily unavailable.", retryable=True)
    except Exception:
        logger.exception("tool execution failed", extra={"tool": name, "vapi_call_id": call_id})
        return _failure("TOOL_ERROR", "Something went wrong. Please try again.", retryable=True)

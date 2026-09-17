"""Single authenticated Vapi server endpoint for tool calls and lifecycle events."""

import json
import logging

from fastapi import APIRouter, Depends, Request
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

from app.api.deps import get_db
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.rate_limit import vapi_ip_limiter
from app.integrations.vapi.auth import verify_vapi_signature
from app.integrations.vapi.messages import parse_server_message
from app.services import call_service, tool_service

logger = logging.getLogger("app.vapi")

router = APIRouter(tags=["integrations"])

ACK = {"received": True}


@router.post("/integrations/vapi/server")
async def vapi_server(request: Request, db: AsyncDatabase = Depends(get_db)):
    settings = get_settings()

    forwarded = request.headers.get("x-forwarded-for")
    ip = forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else "unknown")
    if not vapi_ip_limiter.allow(f"vapi:{ip}"):
        raise AppError("RATE_LIMITED", "Too many requests.", http_status=429, retryable=True)

    raw_body = await request.body()
    if len(raw_body) > settings.max_request_body_bytes:
        raise AppError("PAYLOAD_TOO_LARGE", "Request body is too large.", http_status=413)

    verify_vapi_signature(
        raw_body,
        request.headers.get(settings.vapi_signature_header),
        request.headers.get(settings.vapi_timestamp_header),
        settings.vapi_hmac_secret,
        settings.vapi_max_timestamp_skew_seconds,
    )

    try:
        payload = json.loads(raw_body)
    except ValueError as exc:
        raise AppError("INVALID_PAYLOAD", "Request body is not valid JSON.", http_status=400) from exc

    message = parse_server_message(payload)
    if not message.call_id:
        # Nothing we can do without a call identity; acknowledge to stop retries.
        logger.warning("vapi message without call id", extra={"route": "vapi/server"})
        return ACK

    try:
        business = await call_service.resolve_business(db, message)
    except PyMongoError as exc:
        raise AppError("SERVICE_UNAVAILABLE", "Database is unavailable.", http_status=503, retryable=True) from exc

    if message.type == "tool-calls":
        results = []
        for tool_call in message.tool_calls:
            try:
                result = await tool_service.execute_tool(
                    db, business, message.call_id, tool_call.name, tool_call.arguments
                )
            except Exception:
                logger.exception("tool dispatch failed", extra={"tool": tool_call.name, "vapi_call_id": message.call_id})
                result = {"success": False, "error": {"code": "TOOL_ERROR", "message": "Something went wrong.", "retryable": True}}
            results.append({"toolCallId": tool_call.id, "result": result})
        return {"results": results}

    if message.type == "status-update":
        try:
            await call_service.handle_status_update(db, business, message)
        except PyMongoError as exc:
            # Retryable failure: Vapi retries 5xx, so the event is not lost.
            logger.error("status update persistence failed", extra={"vapi_call_id": message.call_id})
            raise AppError("SERVICE_UNAVAILABLE", "Call update could not be saved.", http_status=503, retryable=True) from exc
        return ACK

    if message.type == "end-of-call-report":
        try:
            await call_service.handle_end_of_call_report(db, business, message)
        except PyMongoError as exc:
            logger.error("end-of-call persistence failed", extra={"vapi_call_id": message.call_id})
            raise AppError("SERVICE_UNAVAILABLE", "Call report could not be saved.", http_status=503, retryable=True) from exc
        return ACK

    # Other lifecycle/informational events are acknowledged without work.
    return ACK

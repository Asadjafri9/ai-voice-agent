"""Parse Vapi server-message envelopes into normalized events.

Vapi posts `{ "message": { "type": ..., "call": {...}, ... } }`. Tool calls may
arrive under `toolCalls`, `toolCallList`, or `toolWithToolCallList` depending on
the assistant/tooling version, so all shapes are handled.

Lifecycle fields (status, startedAt, endedAt, endedReason) can appear either at
the message level (current production shape) or nested inside `call` (legacy),
so consumers always read the normalized fields on `VapiServerMessage` instead of
provider dictionaries. Structured outputs arrive wrapped as `{name, result}`;
the wrapper is unwrapped here once.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.core.time import parse_instant


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class VapiServerMessage:
    type: str
    call_id: str | None
    phone_number_id: str | None
    assistant_id: str | None
    caller_phone: str | None
    call_type: str | None = None
    status: str | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None
    ended_reason: str | None = None
    transcript: str | None = None
    messages: list = field(default_factory=list)
    structured_output: dict | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)
    call: dict = field(default_factory=dict)
    artifact: dict = field(default_factory=dict)
    raw: dict = field(default_factory=dict)


def _unwrap(payload: dict) -> dict:
    message = payload.get("message")
    if isinstance(message, dict):
        return message
    return payload


def _extract_tool_calls(message: dict) -> list[ToolCall]:
    calls: list[ToolCall] = []

    for entry in message.get("toolCallList") or []:
        calls.append(
            ToolCall(
                id=entry.get("id") or entry.get("toolCallId") or "",
                name=(entry.get("function") or {}).get("name") or entry.get("name") or "",
                arguments=(entry.get("function") or {}).get("arguments") or entry.get("arguments") or {},
            )
        )

    for entry in message.get("toolCalls") or []:
        calls.append(
            ToolCall(
                id=entry.get("id") or "",
                name=(entry.get("function") or {}).get("name") or "",
                arguments=(entry.get("function") or {}).get("arguments") or {},
            )
        )

    for entry in message.get("toolWithToolCallList") or []:
        tool_call = entry.get("toolCall") or {}
        calls.append(
            ToolCall(
                id=tool_call.get("id") or "",
                name=(entry.get("function") or {}).get("name") or (entry.get("tool") or {}).get("function", {}).get("name") or "",
                arguments=(entry.get("function") or {}).get("arguments") or {},
            )
        )

    # Arguments can arrive as a JSON string.
    for call in calls:
        if isinstance(call.arguments, str):
            import json

            try:
                call.arguments = json.loads(call.arguments)
            except ValueError:
                call.arguments = {}
    return calls


def _unwrap_result(value: Any) -> dict | None:
    """Unwrap a structured-output entry. Current Vapi shape is `{name, result}`;
    legacy payloads stored the result object directly."""
    if not isinstance(value, dict):
        return None
    nested = value.get("result")
    if isinstance(nested, dict):
        return nested
    return value if value else None


def _structured_output(artifact: dict, message: dict) -> dict | None:
    """Return the newest structured output's unwrapped result, with legacy fallbacks."""
    outputs = (
        artifact.get("structuredOutputs")
        or message.get("structuredOutputs")
        or {}
    )
    candidates: list = []
    if isinstance(outputs, dict):
        candidates = [outputs[key] for key in sorted(outputs.keys())]
    elif isinstance(outputs, list):
        candidates = outputs
    result = None
    for value in candidates:
        unwrapped = _unwrap_result(value)
        if unwrapped:
            result = unwrapped  # newest wins
    if result is not None:
        return result
    return _unwrap_result(artifact.get("structuredOutput") or message.get("structuredOutput"))


def parse_server_message(payload: dict) -> VapiServerMessage:
    message = _unwrap(payload)
    call = message.get("call") or {}
    artifact = message.get("artifact") or call.get("artifact") or {}
    customer = call.get("customer") or message.get("customer") or {}

    return VapiServerMessage(
        type=message.get("type") or "",
        call_id=call.get("id") or message.get("callId"),
        phone_number_id=call.get("phoneNumberId") or (call.get("phoneNumber") or {}).get("id"),
        assistant_id=call.get("assistantId") or (message.get("assistant") or {}).get("id") or (call.get("assistant") or {}).get("id"),
        caller_phone=customer.get("number") or call.get("customer", {}).get("number"),
        call_type=call.get("type"),
        status=message.get("status") or call.get("status"),
        started_at=parse_instant(message.get("startedAt") or call.get("startedAt")),
        ended_at=parse_instant(message.get("endedAt") or call.get("endedAt")),
        ended_reason=message.get("endedReason") or call.get("endedReason"),
        transcript=artifact.get("transcript") or message.get("transcript") or call.get("transcript"),
        messages=artifact.get("messages") or message.get("messages") or call.get("messages") or [],
        structured_output=_structured_output(artifact, message),
        tool_calls=_extract_tool_calls(message),
        call=call,
        artifact=artifact,
        raw=message,
    )


def message_from_remote_call(remote: dict) -> VapiServerMessage:
    """Normalize a `GET /call/{id}` response into the same event shape the
    webhook handlers consume, so reconciliation hydrates identical fields."""
    payload = {
        "message": {
            "type": "end-of-call-report",
            "call": remote,
            "artifact": remote.get("artifact") or {},
        }
    }
    return parse_server_message(payload)

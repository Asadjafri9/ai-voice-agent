"""Parse Vapi server-message envelopes into normalized events.

Vapi posts `{ "message": { "type": ..., "call": {...}, ... } }`. Tool calls may
arrive under `toolCalls`, `toolCallList`, or `toolWithToolCallList` depending on
the assistant/tooling version, so all shapes are handled.
"""

from dataclasses import dataclass, field
from typing import Any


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


def parse_server_message(payload: dict) -> VapiServerMessage:
    message = _unwrap(payload)
    call = message.get("call") or {}
    customer = call.get("customer") or message.get("customer") or {}

    return VapiServerMessage(
        type=message.get("type") or "",
        call_id=call.get("id") or message.get("callId"),
        phone_number_id=call.get("phoneNumberId") or (call.get("phoneNumber") or {}).get("id"),
        assistant_id=call.get("assistantId") or (message.get("assistant") or {}).get("id") or (call.get("assistant") or {}).get("id"),
        caller_phone=customer.get("number") or call.get("customer", {}).get("number"),
        tool_calls=_extract_tool_calls(message),
        call=call,
        artifact=message.get("artifact") or call.get("artifact") or {},
        raw=message,
    )

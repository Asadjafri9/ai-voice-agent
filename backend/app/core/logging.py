"""Structured logging: JSON lines with request correlation. Never log bodies, tokens, or PII payloads."""

import contextvars
import json
import logging
import re
import sys
from datetime import datetime, timezone

request_id_ctx: contextvars.ContextVar[str | None] = contextvars.ContextVar("request_id", default=None)

REDACTED = "[redacted]"
_PHONE_RE = re.compile(r"\+?1?\d[\d\s().-]{8,}\d")
_SECRET_KEYS = {"password", "password_hash", "token", "token_hash", "secret", "api_key", "authorization"}


def redact(value):
    """Best-effort redaction for structured extras."""
    if isinstance(value, str) and _PHONE_RE.match(value):
        return REDACTED
    if isinstance(value, dict):
        return {k: (REDACTED if str(k).lower() in _SECRET_KEYS else redact(v)) for k, v in value.items()}
    return value


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact(record.getMessage()),
        }
        request_id = request_id_ctx.get()
        if request_id:
            payload["request_id"] = request_id
        for key in ("env", "route", "status", "latency_ms", "vapi_call_id", "tool", "appointment_id", "error_code"):
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = redact(value)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: str, env: str) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())
    logging.getLogger("app").info("logging configured", extra={"env": env})

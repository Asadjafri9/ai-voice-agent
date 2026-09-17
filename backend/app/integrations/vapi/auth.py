"""HMAC verification for Vapi server messages.

Vapi signs `timestamp + "." + raw_body` with the credential secret (HMAC-SHA256,
hex digest) and sends it in the configured signature header alongside a
timestamp header. Replay risk is reduced by rejecting stale timestamps.
"""

import base64
import hashlib
import hmac
import time

from app.core.errors import AppError


def _unauthorized(message: str) -> AppError:
    return AppError("INVALID_SIGNATURE", message, http_status=401)


def _timestamp_seconds(timestamp: str) -> float:
    try:
        value = float(timestamp.strip())
    except (ValueError, AttributeError):
        raise _unauthorized("Invalid Vapi timestamp")
    if value > 1e12:  # milliseconds
        value /= 1000.0
    return value


def verify_vapi_signature(
    raw_body: bytes,
    signature: str | None,
    timestamp: str | None,
    secret: str,
    max_skew_seconds: int,
) -> None:
    if not secret:
        raise _unauthorized("Vapi authentication is not configured")
    if not signature or not timestamp:
        raise _unauthorized("Missing Vapi authentication headers")

    ts_seconds = _timestamp_seconds(timestamp)
    if abs(time.time() - ts_seconds) > max_skew_seconds:
        raise _unauthorized("Stale Vapi request")

    signed_payload = timestamp.strip().encode() + b"." + raw_body
    expected = hmac.new(secret.encode(), signed_payload, hashlib.sha256)
    expected_hex = expected.hexdigest()
    expected_b64 = base64.b64encode(expected.digest()).decode()

    presented = signature.strip().lower()
    for prefix in ("sha256=", "v1=", "hmac="):
        if presented.startswith(prefix):
            presented = presented[len(prefix):]

    if not (
        hmac.compare_digest(presented, expected_hex)
        or hmac.compare_digest(presented, expected_b64.lower())
    ):
        raise _unauthorized("Invalid Vapi signature")

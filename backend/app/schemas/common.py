"""Serialization helpers: ObjectId -> str, datetime -> ISO-8601."""

from datetime import datetime
from typing import Any

from bson import ObjectId

from app.core.time import ensure_utc


def serialize(value: Any) -> Any:
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, datetime):
        return ensure_utc(value).isoformat()
    if isinstance(value, dict):
        return {key: serialize(item) for key, item in value.items()}
    if isinstance(value, list):
        return [serialize(item) for item in value]
    return value


def public_doc(doc: dict | None, drop: tuple[str, ...] = ()) -> dict | None:
    if doc is None:
        return None
    cleaned = {key: value for key, value in doc.items() if key not in drop}
    if "_id" in cleaned:
        cleaned["id"] = str(cleaned.pop("_id"))
    return serialize(cleaned)

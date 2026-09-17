"""Opaque session tokens: only the SHA-256 hash is persisted."""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from app.core.config import get_settings
from app.core.time import utc_now


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


async def create_session(db, admin_user: dict) -> str:
    settings = get_settings()
    token = secrets.token_urlsafe(32)
    now = utc_now()
    await db.sessions.insert_one(
        {
            "admin_user_id": admin_user["_id"],
            "token_hash": hash_session_token(token),
            "created_at": now,
            "expires_at": now + timedelta(hours=settings.auth_session_ttl_hours),
            "revoked_at": None,
        }
    )
    return token


async def get_admin_for_session(db, token: str | None) -> dict | None:
    if not token:
        return None
    session = await db.sessions.find_one(
        {
            "token_hash": hash_session_token(token),
            "revoked_at": None,
            "expires_at": {"$gt": utc_now()},
        }
    )
    if not session:
        return None
    return await db.admin_users.find_one({"_id": session["admin_user_id"], "active": True})


async def revoke_session(db, token: str | None) -> None:
    if token:
        await db.sessions.update_one(
            {"token_hash": hash_session_token(token), "revoked_at": None},
            {"$set": {"revoked_at": utc_now()}},
        )

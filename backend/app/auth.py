import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, VerifyMismatchError
from pymongo.database import Database

from .config import get_settings

password_hasher = PasswordHasher()


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError):
        return False


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(database: Database, admin_user: dict) -> str:
    """Create a random opaque token; only its SHA-256 hash is persisted."""
    settings = get_settings()
    token = secrets.token_urlsafe(32)
    now = utc_now()
    database.sessions.insert_one(
        {
            "admin_user_id": admin_user["_id"],
            "token_hash": hash_session_token(token),
            "created_at": now,
            "expires_at": now + timedelta(hours=settings.auth_session_ttl_hours),
            "revoked_at": None,
        }
    )
    return token


def get_admin_for_session(database: Database, token: str | None) -> dict | None:
    if not token:
        return None
    session = database.sessions.find_one(
        {"token_hash": hash_session_token(token), "revoked_at": None, "expires_at": {"$gt": utc_now()}}
    )
    if not session:
        return None
    return database.admin_users.find_one({"_id": session["admin_user_id"], "active": True})


def revoke_session(database: Database, token: str | None) -> None:
    if token:
        database.sessions.update_one(
            {"token_hash": hash_session_token(token), "revoked_at": None},
            {"$set": {"revoked_at": utc_now()}},
        )

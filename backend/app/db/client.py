"""Shared AsyncMongoClient lifecycle."""

import asyncio

from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

from app.core.config import get_settings
from app.core.errors import service_unavailable

_client: AsyncMongoClient | None = None


async def connect() -> None:
    global _client
    settings = get_settings()
    _client = AsyncMongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=5000)


async def close() -> None:
    global _client
    if _client is not None:
        await _client.close()
        _client = None


def get_client() -> AsyncMongoClient:
    if _client is None:
        raise RuntimeError("MongoDB client is not connected")
    return _client


def get_database() -> AsyncDatabase:
    settings = get_settings()
    return get_client()[settings.mongodb_database]


def override_client(client: AsyncMongoClient | None) -> None:
    """Test hook: inject or clear the shared client."""
    global _client
    _client = client


async def ping() -> None:
    try:
        await asyncio.wait_for(get_database().command("ping"), timeout=3)
    except (PyMongoError, asyncio.TimeoutError) as exc:
        raise service_unavailable("Database is unavailable") from exc

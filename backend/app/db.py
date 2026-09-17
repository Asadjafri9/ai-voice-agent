from functools import lru_cache

from pymongo import MongoClient

from .config import get_settings


@lru_cache
def get_client() -> MongoClient:
    settings = get_settings()
    return MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=1500)


def get_database():
    settings = get_settings()
    return get_client()[settings.mongodb_database]

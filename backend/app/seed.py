"""Create the local demo admin in MongoDB using values from backend/.env."""

from .auth import hash_password
from .config import get_settings
from .db import get_database


def seed_demo() -> None:
    settings = get_settings()
    database = get_database()
    database.admin_users.create_index("email", unique=True)
    database.sessions.create_index("token_hash", unique=True)
    database.sessions.create_index("expires_at", expireAfterSeconds=0)
    database.admin_users.update_one(
        {"email": settings.demo_admin_email.lower()},
        {
            "$set": {
                "email": settings.demo_admin_email.lower(),
                "business_id": "demo-business",
                "role": "admin",
                "active": True,
            },
            "$setOnInsert": {"password_hash": hash_password(settings.demo_admin_password)},
        },
        upsert=True,
    )
    print(f"Seeded demo admin: {settings.demo_admin_email}")


if __name__ == "__main__":
    seed_demo()

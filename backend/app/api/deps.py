"""Shared dependencies: DB handle and the authenticated admin context."""

from dataclasses import dataclass

from bson import ObjectId
from fastapi import Cookie, Depends, Request
from pymongo.asynchronous.database import AsyncDatabase

from app.auth.sessions import get_admin_for_session
from app.core.config import get_settings
from app.core.errors import AppError, forbidden, service_unavailable, unauthorized
from app.db.client import get_database
from pymongo.errors import PyMongoError


def get_db() -> AsyncDatabase:
    return get_database()


@dataclass
class AdminContext:
    admin: dict
    business: dict

    @property
    def business_id(self):
        return self.business["_id"]


async def get_admin_context(
    request: Request,
    db: AsyncDatabase = Depends(get_db),
) -> AdminContext:
    """Resolve session -> active admin -> their business. Tenant filter source."""
    settings = get_settings()
    token = request.cookies.get(settings.auth_cookie_name)
    try:
        admin = await get_admin_for_session(db, token)
    except PyMongoError as exc:
        raise service_unavailable("Database is unavailable") from exc
    if not admin:
        raise unauthorized()
    business_id = admin.get("business_id")
    business = None
    if business_id:
        business = await db.businesses.find_one(
            {"_id": business_id if isinstance(business_id, ObjectId) else ObjectId(str(business_id))}
        )
    if not business or not business.get("active"):
        raise forbidden("No active business is linked to this account")
    return AdminContext(admin=admin, business=business)

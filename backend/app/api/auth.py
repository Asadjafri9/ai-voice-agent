from fastapi import APIRouter, Depends, Request, Response
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

from app.api.deps import AdminContext, get_admin_context, get_db
from app.auth.passwords import verify_password
from app.auth.sessions import create_session, revoke_session
from app.core.config import get_settings
from app.core.errors import AppError, service_unavailable
from app.core.rate_limit import login_email_limiter, login_ip_limiter
from app.schemas.auth import LoginRequest

router = APIRouter(tags=["auth"])


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@router.post("/auth/login")
async def login(payload: LoginRequest, request: Request, response: Response, db: AsyncDatabase = Depends(get_db)) -> dict:
    settings = get_settings()
    ip = _client_ip(request)
    email = payload.email.lower()

    if not login_ip_limiter.allow(f"login:{ip}") or not login_email_limiter.allow(f"login:{email}"):
        raise AppError("RATE_LIMITED", "Too many sign-in attempts. Please wait and try again.", http_status=429, retryable=True)

    try:
        admin = await db.admin_users.find_one({"email": email, "active": True})
    except PyMongoError as exc:
        raise service_unavailable("Database is unavailable") from exc

    if not admin or not verify_password(payload.password, admin["password_hash"]):
        raise AppError("INVALID_CREDENTIALS", "Invalid email or password", http_status=401)

    token = await create_session(db, admin)
    response.set_cookie(
        settings.auth_cookie_name,
        token,
        httponly=True,
        samesite="lax",
        secure=settings.is_production,
        max_age=settings.auth_session_ttl_hours * 3600,
        path="/",
    )
    return {"success": True, "email": admin["email"]}


@router.get("/auth/me")
async def me(ctx: AdminContext = Depends(get_admin_context)) -> dict:
    return {
        "email": ctx.admin["email"],
        "business_id": str(ctx.business_id),
        "business_name": ctx.business.get("name"),
        "role": ctx.admin.get("role", "admin"),
    }


@router.post("/auth/logout")
async def logout(request: Request, response: Response, db: AsyncDatabase = Depends(get_db)) -> dict:
    settings = get_settings()
    try:
        await revoke_session(db, request.cookies.get(settings.auth_cookie_name))
    except PyMongoError as exc:
        raise service_unavailable("Database is unavailable") from exc
    response.delete_cookie(settings.auth_cookie_name, path="/")
    return {"success": True}

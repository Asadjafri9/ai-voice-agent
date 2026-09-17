from typing import Annotated

from fastapi import Cookie, FastAPI, HTTPException, Response, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr

from .auth import create_session, get_admin_for_session, revoke_session, verify_password
from .config import get_settings
from .db import get_database

settings = get_settings()
app = FastAPI(title="HVAC AI Voice Agent API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


@app.get(f"{settings.api_prefix}/health/live")
def liveness() -> dict[str, str]:
    return {"status": "ok", "service": "backend"}


@app.get(f"{settings.api_prefix}/health/ready")
def readiness() -> dict[str, str]:
    try:
        get_database().command("ping")
    except Exception as exc:
        raise HTTPException(status_code=503, detail="MongoDB is unavailable") from exc
    return {"status": "ready", "service": "backend"}


@app.post(f"{settings.api_prefix}/auth/login")
def login(payload: LoginRequest, response: Response) -> dict[str, str]:
    """Authenticate an admin stored in MongoDB and issue an HTTP-only demo session."""
    try:
        database = get_database()
        admin = database.admin_users.find_one({"email": payload.email.lower(), "active": True})
    except Exception as exc:
        raise HTTPException(status_code=503, detail="MongoDB is unavailable") from exc

    if not admin or not verify_password(payload.password, admin["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    response.set_cookie(settings.auth_cookie_name, create_session(database, admin), httponly=True, samesite="lax", secure=settings.app_env == "production", max_age=settings.auth_session_ttl_hours * 3600)
    return {"message": "Logged in"}


@app.get(f"{settings.api_prefix}/auth/me")
def current_user(session: Annotated[str | None, Cookie(alias=settings.auth_cookie_name)] = None) -> dict[str, str]:
    try:
        admin = get_admin_for_session(get_database(), session)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="MongoDB is unavailable") from exc
    if not admin:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    return {"email": admin["email"], "business_id": str(admin["business_id"])}


@app.post(f"{settings.api_prefix}/auth/logout")
def logout(response: Response, session: Annotated[str | None, Cookie(alias=settings.auth_cookie_name)] = None) -> dict[str, str]:
    try:
        revoke_session(get_database(), session)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="MongoDB is unavailable") from exc
    response.delete_cookie(settings.auth_cookie_name)
    return {"message": "Logged out"}


@app.get(f"{settings.api_prefix}/dashboard/summary")
def dashboard_summary(session: Annotated[str | None, Cookie(alias=settings.auth_cookie_name)] = None) -> dict[str, object]:
    """Placeholder for call and appointment metrics from the reviewed MVP plan."""
    try:
        if not get_admin_for_session(get_database(), session):
            raise HTTPException(status_code=401, detail="Not authenticated")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail="MongoDB is unavailable") from exc
    return {"calls_today": 0, "appointments_today": 0, "recent_calls": []}

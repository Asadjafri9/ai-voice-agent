from fastapi import APIRouter

from app.db.client import ping

router = APIRouter(tags=["health"])


@router.get("/health/live")
async def liveness() -> dict:
    return {"status": "ok", "service": "backend"}


@router.get("/health/ready")
async def readiness() -> dict:
    await ping()
    return {"status": "ready", "service": "backend"}

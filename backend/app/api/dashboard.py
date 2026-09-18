from fastapi import APIRouter, Depends, Query
from pymongo.asynchronous.database import AsyncDatabase

from app.api.deps import AdminContext, get_admin_context, get_db
from app.services import dashboard_service

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard/overview")
async def overview(
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncDatabase = Depends(get_db),
    trend_days: int = Query(default=7, ge=1, le=30),
    period: str = Query(default="7d", pattern="^(today|7d|30d)$"),
) -> dict:
    """One consistent overview payload aggregated against business-local days."""
    return await dashboard_service.overview(db, ctx.business, period, trend_days)


@router.get("/dashboard/summary")
async def summary(
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncDatabase = Depends(get_db),
    date: str | None = Query(default=None, max_length=10),
) -> dict:
    return await dashboard_service.summary(db, ctx.business, date)


@router.get("/dashboard/activity")
async def activity(
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncDatabase = Depends(get_db),
    limit: int = Query(default=10, ge=1, le=50),
) -> dict:
    """Legacy merged feed — kept for API compatibility; new clients use /overview."""
    return {"activity": await dashboard_service.activity(db, ctx.business, limit)}

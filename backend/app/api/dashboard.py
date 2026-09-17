from fastapi import APIRouter, Depends, Query
from pymongo.asynchronous.database import AsyncDatabase

from app.api.deps import AdminContext, get_admin_context, get_db
from app.services import dashboard_service

router = APIRouter(tags=["dashboard"])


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
    return {"activity": await dashboard_service.activity(db, ctx.business, limit)}

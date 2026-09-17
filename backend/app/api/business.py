from fastapi import APIRouter, Depends
from pymongo.asynchronous.database import AsyncDatabase

from app.api.deps import AdminContext, get_admin_context, get_db
from app.schemas.business import BusinessPatchRequest, VoicePatchRequest
from app.schemas.common import public_doc
from app.services import business_service

router = APIRouter(tags=["business"])


@router.get("/business")
async def get_business(ctx: AdminContext = Depends(get_admin_context)) -> dict:
    return {"business": public_doc(ctx.business)}


@router.patch("/business")
async def patch_business(
    payload: BusinessPatchRequest,
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncDatabase = Depends(get_db),
) -> dict:
    updated = await business_service.patch_business(db, ctx.business, payload.model_dump(exclude_unset=True))
    return {"business": public_doc(updated)}


@router.patch("/business/voice")
async def patch_voice(
    payload: VoicePatchRequest,
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncDatabase = Depends(get_db),
) -> dict:
    updated = await business_service.patch_voice(
        db, ctx.business, payload.assistant_name, payload.greeting
    )
    return {"business": public_doc(updated)}

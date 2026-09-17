from fastapi import APIRouter, Depends
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.api.deps import AdminContext, get_admin_context, get_db
from app.core.errors import AppError, not_found
from app.repositories import services_repo
from app.schemas.common import public_doc
from app.schemas.services import ServiceCreateRequest, ServicePatchRequest

router = APIRouter(tags=["services"])


@router.get("/services")
async def list_services(ctx: AdminContext = Depends(get_admin_context), db: AsyncDatabase = Depends(get_db)) -> dict:
    docs = await services_repo.list_all(db, ctx.business_id)
    return {"services": [public_doc(doc) for doc in docs]}


@router.post("/services", status_code=201)
async def create_service(
    payload: ServiceCreateRequest,
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncDatabase = Depends(get_db),
) -> dict:
    try:
        doc = await services_repo.create(db, ctx.business_id, payload.model_dump())
    except DuplicateKeyError as exc:
        raise AppError("SERVICE_EXISTS", "A service with that slug already exists.", http_status=409) from exc
    return {"service": public_doc(doc)}


@router.patch("/services/{service_id}")
async def patch_service(
    service_id: str,
    payload: ServicePatchRequest,
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncDatabase = Depends(get_db),
) -> dict:
    existing = await services_repo.get_by_id(db, ctx.business_id, service_id)
    if not existing:
        raise not_found("Service")
    doc = await services_repo.update(db, ctx.business_id, service_id, payload.model_dump(exclude_unset=True))
    return {"service": public_doc(doc)}

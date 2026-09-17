from fastapi import APIRouter, Depends, Query
from pymongo.asynchronous.database import AsyncDatabase

from app.api.deps import AdminContext, get_admin_context, get_db
from app.core.errors import not_found
from app.repositories import appointments, customers
from app.schemas.common import public_doc

router = APIRouter(tags=["customers"])


@router.get("/customers")
async def list_customers(
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncDatabase = Depends(get_db),
    cursor: str | None = None,
    search: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=25, ge=1, le=100),
) -> dict:
    docs, next_cursor = await customers.list_customers(db, ctx.business_id, cursor, search, limit)
    return {"customers": [public_doc(doc) for doc in docs], "next_cursor": next_cursor}


@router.get("/customers/{customer_id}")
async def get_customer(
    customer_id: str,
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncDatabase = Depends(get_db),
) -> dict:
    doc = await customers.get_by_id(db, ctx.business_id, customer_id)
    if not doc:
        raise not_found("Customer")
    history = await appointments.list_for_customer(db, ctx.business_id, customer_id)
    return {"customer": public_doc(doc), "appointments": [public_doc(a) for a in history]}

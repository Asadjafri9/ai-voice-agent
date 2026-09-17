from datetime import datetime

from fastapi import APIRouter, Depends, Query
from pymongo.asynchronous.database import AsyncDatabase

from app.api.deps import AdminContext, get_admin_context, get_db
from app.core.errors import not_found
from app.core.time import ensure_utc, local_label
from app.repositories import appointments, customers
from app.schemas.appointments import AppointmentStatusRequest
from app.schemas.common import public_doc
from app.services import booking_service

router = APIRouter(tags=["appointments"])


def _view(doc: dict, timezone_name: str) -> dict:
    out = public_doc(doc)
    out["label"] = local_label(doc["start_at"], doc["end_at"], timezone_name)
    return out


@router.get("/appointments")
async def list_appointments(
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncDatabase = Depends(get_db),
    cursor: str | None = None,
    from_: datetime | None = Query(default=None, alias="from"),
    to: datetime | None = None,
    status: str | None = Query(default=None, max_length=20),
    limit: int = Query(default=25, ge=1, le=100),
) -> dict:
    docs, next_cursor = await appointments.list_appointments(
        db,
        ctx.business_id,
        cursor,
        limit,
        start=ensure_utc(from_) if from_ else None,
        end=ensure_utc(to) if to else None,
        status=status,
    )
    return {"appointments": [_view(d, ctx.business["timezone"]) for d in docs], "next_cursor": next_cursor}


@router.get("/appointments/{appointment_id}")
async def get_appointment(
    appointment_id: str,
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncDatabase = Depends(get_db),
) -> dict:
    doc = await appointments.get_by_id(db, ctx.business_id, appointment_id)
    if not doc:
        raise not_found("Appointment")
    customer = await customers.get_by_id(db, ctx.business_id, doc["customer_id"])
    return {"appointment": _view(doc, ctx.business["timezone"]), "customer": public_doc(customer)}


@router.patch("/appointments/{appointment_id}/status")
async def patch_status(
    appointment_id: str,
    payload: AppointmentStatusRequest,
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncDatabase = Depends(get_db),
) -> dict:
    doc = await booking_service.transition_status(db, ctx.business_id, appointment_id, payload.status)
    return {"appointment": _view(doc, ctx.business["timezone"])}

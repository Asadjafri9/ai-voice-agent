from fastapi import APIRouter, Depends, Query
from pymongo.asynchronous.database import AsyncDatabase

from app.api.deps import AdminContext, get_admin_context, get_db
from app.core.errors import not_found
from app.core.time import range_bounds
from app.repositories import appointments, calls, customers
from app.schemas.appointments import AppointmentStatusRequest
from app.schemas.common import public_doc, serialize
from app.services import appointment_service, booking_service

router = APIRouter(tags=["appointments"])


def _view(doc: dict, timezone_name: str) -> dict:
    return appointment_service.appointment_view(doc, timezone_name)


@router.get("/appointments")
async def list_appointments(
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncDatabase = Depends(get_db),
    scope: str = Query(default="all", max_length=12),
    cursor: str | None = None,
    from_: str | None = Query(default=None, alias="from", max_length=40),
    to: str | None = Query(default=None, max_length=40),
    created_from: str | None = Query(default=None, max_length=40),
    created_to: str | None = Query(default=None, max_length=40),
    status: str | None = Query(default=None, max_length=20),
    service: str | None = Query(default=None, max_length=60),
    search: str | None = Query(default=None, max_length=80),
    limit: int = Query(default=50, ge=1, le=100),
) -> dict:
    start_utc, end_utc = range_bounds(ctx.business["timezone"], from_, to)
    created_start, created_end = range_bounds(ctx.business["timezone"], created_from, created_to)
    result = await appointment_service.list_scoped(
        db,
        ctx.business,
        scope,
        cursor=cursor,
        limit=limit,
        search=search,
        status=status,
        service=service,
        from_=start_utc,
        to=end_utc,
        created_from=created_start,
        created_to=created_end,
    )
    result["counts"] = await appointment_service.scope_counts(db, ctx.business)
    result["timezone"] = ctx.business["timezone"]
    return result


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
    if doc.get("service_id"):
        service = await db.services.find_one({"_id": doc["service_id"]})
        doc = {**doc, "_service": service}
    doc = {**doc, "_customer": customer}
    view = _view(doc, ctx.business["timezone"])
    view["status_history"] = serialize(doc.get("status_history") or [])

    linked_call = None
    if doc.get("vapi_call_id"):
        linked = await calls.get_by_vapi_id(db, ctx.business_id, doc["vapi_call_id"])
        if linked:
            linked_call = {"id": str(linked["_id"]), "outcome": linked.get("outcome")}
    return {
        "appointment": view,
        "customer": public_doc(customer),
        "call": linked_call,
        "timezone": ctx.business["timezone"],
    }


@router.patch("/appointments/{appointment_id}/status")
async def patch_status(
    appointment_id: str,
    payload: AppointmentStatusRequest,
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncDatabase = Depends(get_db),
) -> dict:
    doc = await booking_service.transition_status(db, ctx.business_id, appointment_id, payload.status)
    return {"appointment": _view(doc, ctx.business["timezone"])}

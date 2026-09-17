from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query
from pymongo.asynchronous.database import AsyncDatabase

from app.api.deps import AdminContext, get_admin_context, get_db
from app.core.time import ensure_utc, local_label, utc_now
from app.schemas.availability import RepeatingScheduleRequest, SlotCreateRequest, SlotPatchRequest
from app.schemas.common import public_doc
from app.services import availability_service

router = APIRouter(tags=["availability"])


def _slot_view(slot: dict, timezone_name: str) -> dict:
    doc = public_doc(slot)
    doc["label"] = local_label(slot["start_at"], slot["end_at"], timezone_name)
    doc["local_date"] = availability_service.to_local(slot["start_at"], timezone_name).date().isoformat()
    doc["remaining"] = slot["capacity"] - slot["booked_count"]
    doc["state"] = availability_service.slot_state(slot)
    return doc


@router.get("/availability")
async def list_availability(
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncDatabase = Depends(get_db),
    from_: datetime | None = Query(default=None, alias="from"),
    to: datetime | None = None,
) -> dict:
    start = ensure_utc(from_) if from_ else utc_now()
    end = ensure_utc(to) if to else start + timedelta(days=14)
    docs = await availability_service.list_slots(db, ctx.business_id, start, end)
    health = await availability_service.availability_health(db, ctx.business)
    return {
        "slots": [_slot_view(doc, ctx.business["timezone"]) for doc in docs],
        "timezone": ctx.business["timezone"],
        "health": health,
    }


@router.post("/availability/repeating/preview")
async def repeating_preview(
    payload: RepeatingScheduleRequest,
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncDatabase = Depends(get_db),
) -> dict:
    return await availability_service.repeating_preview(db, ctx.business, payload)


@router.post("/availability/repeating", status_code=201)
async def repeating_create(
    payload: RepeatingScheduleRequest,
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncDatabase = Depends(get_db),
) -> dict:
    return await availability_service.repeating_create(db, ctx.business, payload)


@router.post("/availability", status_code=201)
async def create_slot(
    payload: SlotCreateRequest,
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncDatabase = Depends(get_db),
) -> dict:
    slot = await availability_service.create_slot(
        db,
        ctx.business,
        payload.start_at,
        payload.end_at,
        payload.capacity,
        date=payload.date,
        start_time=payload.start_time,
        end_time=payload.end_time,
        allow_outside_hours=payload.allow_outside_hours,
    )
    return {"slot": _slot_view(slot, ctx.business["timezone"])}


@router.patch("/availability/{slot_id}")
async def patch_slot(
    slot_id: str,
    payload: SlotPatchRequest,
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncDatabase = Depends(get_db),
) -> dict:
    slot = await availability_service.update_slot(
        db, ctx.business_id, slot_id, payload.model_dump(exclude_unset=True)
    )
    return {"slot": _slot_view(slot, ctx.business["timezone"])}


@router.delete("/availability/{slot_id}", status_code=204)
async def delete_slot(
    slot_id: str,
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncDatabase = Depends(get_db),
) -> None:
    await availability_service.delete_slot(db, ctx.business_id, slot_id)

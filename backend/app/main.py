import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import appointments, auth, availability, business, calls, customers, dashboard, health, services, vapi
from app.core.config import get_settings
from app.core.errors import AppError, app_error_handler, error_body
from app.core.logging import configure_logging
from app.core.middleware import AccessLogMiddleware, BodySizeLimitMiddleware, RequestIdMiddleware
from app.core.time import utc_now
from app.db.client import close, connect, get_database
from app.db.indexes import ensure_indexes

settings = get_settings()
configure_logging(settings.log_level, settings.app_env)
logger = logging.getLogger("app")


async def _transcript_retention_loop() -> None:
    """Hourly sweep clearing expired transcripts/messages per retention policy."""
    while True:
        await asyncio.sleep(3600)
        try:
            db = get_database()
            await db.calls.update_many(
                {"transcript_expires_at": {"$lt": utc_now()}, "transcript": {"$exists": True}},
                {"$unset": {"transcript": "", "messages": ""}},
            )
        except Exception:
            logger.warning("transcript retention sweep failed")


async def _reconcile_loop() -> None:
    """Backfill once at boot, then repair incomplete calls every five minutes."""
    from app.services import reconcile_service

    while True:
        try:
            await reconcile_service.reconcile_all_businesses(get_database())
        except Exception:
            logger.warning("call reconciliation sweep failed")
        await asyncio.sleep(300)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await connect()
    try:
        await ensure_indexes(get_database())
    except Exception:
        logger.exception("index creation failed at startup")
    retention_task = asyncio.create_task(_transcript_retention_loop())
    reconcile_task = asyncio.create_task(_reconcile_loop())
    yield
    for task in (retention_task, reconcile_task):
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
    await close()


app = FastAPI(title="HVAC AI Voice Agent API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Request-ID"],
)
app.add_middleware(AccessLogMiddleware)
app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_request_body_bytes)
app.add_middleware(RequestIdMiddleware)


@app.exception_handler(AppError)
async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    return await app_error_handler(request, exc)


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None)
    return JSONResponse(
        status_code=422,
        content=error_body("VALIDATION_ERROR", "Request validation failed.", False, request_id),
    )


@app.exception_handler(Exception)
async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("unhandled error")
    request_id = getattr(request.state, "request_id", None)
    return JSONResponse(
        status_code=500,
        content=error_body("INTERNAL_ERROR", "Something went wrong.", True, request_id),
    )


for router in (
    health.router,
    auth.router,
    business.router,
    services.router,
    availability.router,
    customers.router,
    appointments.router,
    calls.router,
    dashboard.router,
    vapi.router,
):
    app.include_router(router, prefix=settings.api_prefix)

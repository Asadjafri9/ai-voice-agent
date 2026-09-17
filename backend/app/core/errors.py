"""Consistent structured error envelope for API and tool responses."""

from fastapi import Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    def __init__(self, code: str, message: str, http_status: int = 400, retryable: bool = False):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status
        self.retryable = retryable


def error_body(code: str, message: str, retryable: bool, request_id: str | None) -> dict:
    return {
        "success": False,
        "error": {
            "code": code,
            "message": message,
            "retryable": retryable,
            "request_id": request_id,
        },
    }


def error_response(request: Request, exc: AppError) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None)
    return JSONResponse(
        status_code=exc.http_status,
        content=error_body(exc.code, exc.message, exc.retryable, request_id),
    )


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return error_response(request, exc)


# Common errors
def unauthorized(message: str = "Authentication required") -> AppError:
    return AppError("UNAUTHORIZED", message, http_status=401)


def forbidden(message: str = "Access denied") -> AppError:
    return AppError("FORBIDDEN", message, http_status=403)


def not_found(resource: str = "Resource") -> AppError:
    return AppError("NOT_FOUND", f"{resource} not found", http_status=404)


def rate_limited() -> AppError:
    return AppError("RATE_LIMITED", "Too many requests. Please try again later.", http_status=429, retryable=True)


def service_unavailable(message: str = "Service temporarily unavailable") -> AppError:
    return AppError("SERVICE_UNAVAILABLE", message, http_status=503, retryable=True)


def validation_error(code: str, message: str) -> AppError:
    return AppError(code, message, http_status=422)

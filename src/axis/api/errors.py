"""One actionable, non-sensitive error contract for every HTTP response."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

import structlog
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

if TYPE_CHECKING:
    from fastapi import FastAPI, Request


_logger = structlog.get_logger(__name__)

_STATUS_ACTIONS: Mapping[int, str] = {
    400: "Correct the request using /openapi.json, then retry.",
    401: "Get a current bearer token from POST /api/v1/auth/token, then retry.",
    403: "Use a principal with the named scope or ask an administrator to grant it.",
    404: "Check the route and resource identifier, then retry.",
    405: "Use one of the HTTP methods listed in the Allow response header.",
    409: "Keep the original idempotent payload or submit a new Idempotency-Key.",
    422: "Correct the listed fields to match /openapi.json, then retry.",
    429: "Wait for the Retry-After interval, then retry.",
    500: "Retry once; if it repeats, report the X-Request-ID to the operator.",
    503: "Check /api/v1/readyz, wait for Retry-After, then retry the same request.",
}


def _action_for(status_code: int, detail: str) -> str:
    lowered = detail.lower()
    if status_code == 401 and "refresh token" in lowered:
        return "Sign in again at POST /api/v1/auth/token and replace both stored tokens."
    if status_code == 400 and "cursor" in lowered:
        return "Discard the cursor and restart pagination without a cursor value."
    if status_code == 400 and "idempotency-key" in lowered:
        return "Send a stable Idempotency-Key header of 4 to 128 characters."
    if status_code == 404 and "taxonomy version" in lowered:
        return (
            "Omit version to request the latest taxonomy, or use a version returned "
            "by GET /api/v1/taxonomy."
        )
    return _STATUS_ACTIONS.get(
        status_code,
        "Correct the request if possible; otherwise report the X-Request-ID to the operator.",
    )


def actionable_detail(status_code: int, detail: object) -> str:
    """Return a stable public message that always includes the caller's next step."""
    message = str(detail).strip() if detail is not None else "request failed"
    if not message:
        message = "request failed"
    if "next:" in message.lower():
        return message
    return f"{message.rstrip('.')}. Next: {_action_for(status_code, message)}"


async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Preserve status and headers while making the public detail actionable."""
    _ = request
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": actionable_detail(exc.status_code, exc.detail)},
        headers=exc.headers,
    )


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Report validation locations without echoing possibly sensitive input values."""
    _ = request
    errors: list[dict[str, Any]] = [
        {
            "location": [str(part) for part in error.get("loc", ())],
            "message": str(error.get("msg", "invalid value")),
            "type": str(error.get("type", "validation_error")),
        }
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={
            "detail": actionable_detail(422, "request validation failed"),
            "errors": errors,
        },
    )


async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Hide exception internals and give operators a request identifier to trace."""
    request_id = request.headers.get("X-Request-ID", "not supplied")
    _logger.exception(
        "http.unexpected_error",
        request_id=request_id,
        error_type=exc.__class__.__name__,
    )
    return JSONResponse(
        status_code=500,
        content={"detail": actionable_detail(500, "unexpected server error")},
    )


def install_error_handlers(app: FastAPI) -> None:
    """Install the complete public error boundary on ``app``."""
    app.add_exception_handler(StarletteHTTPException, http_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, unexpected_error_handler)

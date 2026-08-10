"""FastAPI middleware — request_id binding + latency metric.

For every HTTP request:

1. Generate or read an inbound ``X-Request-ID`` header.
2. Bind it as the structlog contextvar so every log line carries it.
3. Time the request; record a Prometheus histogram observation keyed by
   the route path (the FastAPI-resolved path template, not the raw URL).
4. Echo the request id back as ``X-Request-ID`` on the response.
"""

from __future__ import annotations

import time
import uuid
from typing import TYPE_CHECKING, Protocol, cast

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.routing import Match

from axis.observability.logging import clear_request_id, set_request_id
from axis.observability.metrics import record_http_request

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Iterator

    from starlette.requests import Request
    from starlette.responses import Response
    from starlette.types import Scope


class _MatchableRoute(Protocol):
    path: str

    def matches(self, scope: Scope) -> tuple[Match, Scope]: ...


class _NestedRoutes(Protocol):
    def effective_route_contexts(self) -> Iterator[_MatchableRoute]: ...


def _effective_routes(request: Request) -> Iterator[_MatchableRoute]:
    """Flatten current FastAPI included routers without exposing raw paths."""
    for candidate in request.app.routes:
        if hasattr(candidate, "effective_route_contexts"):
            nested = cast("_NestedRoutes", candidate)
            yield from nested.effective_route_contexts()
        else:
            yield cast("_MatchableRoute", candidate)


class ObservabilityMiddleware(BaseHTTPMiddleware):
    """Tie request_id propagation to latency + counter metrics."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        set_request_id(request_id)

        # Resolve the bounded route template before crossing BaseHTTPMiddleware.
        # Newer Starlette releases isolate scope mutations made by the router,
        # so reading request.scope["route"] after call_next can expose raw IDs.
        route_path = "/__unmatched__"
        partial_path: str | None = None
        for candidate in _effective_routes(request):
            match, _ = candidate.matches(request.scope)
            if match is Match.FULL:
                route_path = candidate.path
                break
            if match is Match.PARTIAL and partial_path is None:
                partial_path = candidate.path
        else:
            if partial_path is not None:
                route_path = partial_path

        started = time.perf_counter()
        response: Response | None = None
        try:
            response = await call_next(request)
            return response
        finally:
            elapsed = time.perf_counter() - started
            status_code = response.status_code if response is not None else 500
            record_http_request(
                method=request.method,
                path=str(route_path),
                status=status_code,
                duration_s=elapsed,
            )
            if response is not None:
                response.headers["X-Request-ID"] = request_id
            clear_request_id()

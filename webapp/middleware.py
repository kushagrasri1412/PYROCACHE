"""Production middleware — CORS, request ID, API key auth, error handling."""

from __future__ import annotations

import time
import uuid

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from pyrocache.logger import webapp_log as log


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Attach a unique request ID to every request for tracing."""

    async def dispatch(self, request: Request, call_next):
        request_id = str(uuid.uuid4())[:8]
        request.state.request_id = request_id

        t0 = time.perf_counter()
        response = await call_next(request)
        elapsed = (time.perf_counter() - t0) * 1000

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Response-Time"] = f"{elapsed:.1f}ms"

        log.info(
            "%s %s %s — %dms — %s",
            request_id,
            request.method,
            request.url.path,
            int(elapsed),
            response.status_code,
        )

        return response


class APIKeyMiddleware(BaseHTTPMiddleware):
    """Protect API endpoints with an optional API key."""

    def __init__(self, app, api_key: str | None = None):
        super().__init__(app)
        self.api_key = api_key

    async def dispatch(self, request: Request, call_next):
        # Skip auth for non-API routes and health check
        if not self.api_key:
            return await call_next(request)

        path = request.url.path
        if not path.startswith("/api/") or path == "/api/health":
            return await call_next(request)

        # Check header or query param
        provided = request.headers.get("X-API-Key") or request.query_params.get("api_key")
        if provided != self.api_key:
            from fastapi.responses import JSONResponse
            return JSONResponse(
                {"error": "Invalid or missing API key", "hint": "Set X-API-Key header or ?api_key= param"},
                status_code=401,
            )

        return await call_next(request)


class ErrorHandlerMiddleware(BaseHTTPMiddleware):
    """Catch unhandled exceptions and return clean JSON errors."""

    async def dispatch(self, request: Request, call_next):
        try:
            return await call_next(request)
        except Exception as e:
            log.error("Unhandled error on %s: %s", request.url.path, str(e))
            from fastapi.responses import JSONResponse
            return JSONResponse(
                {"error": "Internal server error", "detail": str(e)},
                status_code=500,
            )

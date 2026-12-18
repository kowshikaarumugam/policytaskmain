from __future__ import annotations

import hmac

from app.auth import require_admin
from app.domain import Forbidden, Unauthorized
from app.web import JSONResponse, Request, Route


async def health(request: Request) -> JSONResponse:
    _ = request
    return JSONResponse({"status": "ok", "version": "v1"})


async def api_health(request: Request) -> JSONResponse:
    services = request.app.state.services
    with services.db.session() as conn:
        row = conn.execute("SELECT 1 AS ok").fetchone()
    db_ok = bool(row and row["ok"] == 1)
    return JSONResponse({"status": "ok", "version": "v1", "db": "ok" if db_ok else "error"})


async def metrics_view(request: Request) -> JSONResponse:
    services = request.app.state.services
    configured_token = services.settings.metrics_token
    auth_header = request.headers.get("authorization", "").strip()

    if configured_token and auth_header.lower().startswith("bearer "):
        supplied = auth_header.split(None, 1)[1].strip()
        if not hmac.compare_digest(supplied, configured_token):
            raise Unauthorized("Invalid metrics token.", code="not_signed_in")
        return JSONResponse({"version": "v1", "counters": services.metrics.snapshot()})

    try:
        require_admin(request)
    except Unauthorized:
        if configured_token:
            raise Unauthorized("Bearer metrics token or admin sign-in required.", code="not_signed_in")
        raise
    except Forbidden:
        raise
    return JSONResponse({"version": "v1", "counters": services.metrics.snapshot()})


ROUTES = [
    Route("/health", health, methods=["GET"], name="health"),
    Route("/api/v1/health", api_health, methods=["GET"], name="api_health"),
    Route("/api/v1/metrics", metrics_view, methods=["GET"], name="api_metrics"),
]

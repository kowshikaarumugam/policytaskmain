from __future__ import annotations

import importlib
import logging
import pkgutil
from collections.abc import Awaitable, Callable
from pathlib import Path

from app import api as api_pkg
from app.domain import AppError, RateLimited
from app.observability import (
    get_request_id,
    log_event,
    reset_request_id,
    resolve_request_id,
    set_request_id,
)
from app.services import Services, build_services
from app.web import (
    BaseHTTPMiddleware,
    BaseRoute,
    JSONResponse,
    Middleware,
    Mount,
    Request,
    Response,
    Starlette,
    StaticFiles,
)

WEB = Path(__file__).resolve().parent.parent / "web" / "dist"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "form-action 'self'; "
        "frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


def error_response(
    status: int,
    code: str,
    message: str,
    headers: dict[str, str] | None = None,
) -> Response:
    body = {
        "error": {
            "code": code,
            "message": message,
            "request_id": get_request_id(),
        }
    }
    return JSONResponse(body, status_code=status, headers=headers)


def handle_app_error(request: Request, error: Exception) -> Response:
    services: Services | None = getattr(getattr(request, "app", None), "state", None) and getattr(
        request.app.state, "services", None
    )
    if isinstance(error, AppError):
        extra_headers: dict[str, str] | None = None
        if isinstance(error, RateLimited):
            extra_headers = {"Retry-After": str(max(1, int(error.retry_after)))}
        if services is not None:
            services.metrics.inc("errors_total")
        return error_response(error.status, error.code, error.message, headers=extra_headers)

    if services is not None:
        services.metrics.inc("errors_total")
    log_event(
        "unhandled_error",
        level=logging.ERROR,
        path=request.url.path,
        method=request.method,
        error_type=type(error).__name__,
    )
    return error_response(500, "internal_error", "Something went wrong on our side.")


def _attach_standard_headers(response: Response, request_id: str) -> Response:
    for header, value in SECURITY_HEADERS.items():
        if header.lower() not in response.headers:
            response.headers[header] = value
    response.headers["X-Request-Id"] = request_id
    response.headers["X-API-Version"] = "1"
    return response


class Gateway(BaseHTTPMiddleware):
    """Single security gateway: request IDs, size limits, CSRF, error redaction, security headers."""

    @staticmethod
    def refuse(request: Request, app_services: Services) -> Response | None:
        if request.method in SAFE_METHODS:
            return None
        length = request.headers.get("content-length", "0")
        if not length.isdigit() or int(length) > app_services.settings.max_body_bytes:
            return error_response(413, "too_large", "The request is too large.")
        # CSRF: another website cannot add a custom header without our permission.
        uses_cookie = not request.headers.get("authorization")
        if uses_cookie and request.headers.get("x-requested-with") != "policydesk":
            app_services.metrics.inc("csrf_rejected_total")
            return error_response(403, "csrf_check", "Missing X-Requested-With header.")
        return None

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        app_services: Services = request.app.state.services
        req_id = resolve_request_id(request.headers.get("x-request-id"))
        token = set_request_id(req_id)
        try:
            app_services.metrics.inc("requests_total")
            refused = self.refuse(request, app_services)
            if refused is not None:
                return _attach_standard_headers(refused, req_id)

            if request.method not in SAFE_METHODS:
                raw_body = await request.body()
                if len(raw_body) > app_services.settings.max_body_bytes:
                    return _attach_standard_headers(
                        error_response(413, "too_large", "The request is too large."),
                        req_id,
                    )

            try:
                response = await call_next(request)
            except Exception as exc:
                response = handle_app_error(request, exc)

            log_event(
                "http_request",
                method=request.method,
                path=request.url.path,
                status=response.status_code,
            )
            return _attach_standard_headers(response, req_id)
        finally:
            reset_request_id(token)


def discover_routes() -> list[BaseRoute]:
    routes: list[BaseRoute] = []
    module_names = sorted(
        mod.name for mod in pkgutil.iter_modules(api_pkg.__path__) if not mod.name.startswith("_")
    )
    for name in module_names:
        module = importlib.import_module(f"app.api.{name}")
        module_routes = getattr(module, "ROUTES", None) or getattr(module, "routes", ())
        routes.extend(module_routes)
    return routes


def create_app(services: Services | None = None) -> Starlette:
    app_services = services or build_services()
    routes: list[BaseRoute] = discover_routes()
    if WEB.exists():
        routes.append(Mount("/", StaticFiles(directory=str(WEB), html=True), name="web"))

    app = Starlette(
        routes=routes,
        middleware=[Middleware(Gateway)],
        exception_handlers={
            AppError: handle_app_error,
            Exception: handle_app_error,
        },
    )
    app.state.services = app_services
    return app

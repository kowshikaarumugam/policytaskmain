from __future__ import annotations

import json

from app import repo
from app.auth import (
    SESSION_COOKIE_NAME,
    authenticate_user,
    require_user,
    sign_in_with_password,
)
from app.domain import Invalid, RateLimited, User
from app.observability import log_event
from app.web import JSONResponse, Request, Route


def _user_payload(user: User) -> dict[str, object]:
    return {
        "id": user.id,
        "tenant_id": user.tenant_id,
        "email": user.email,
        "name": user.name,
        "role": user.role,
        "department": user.department,
        "readable_departments": sorted(user.readable_departments()),
    }


async def login(request: Request) -> JSONResponse:
    services = request.app.state.services
    client_host = request.client.host if request.client else "unknown"
    wait = services.login_limiter.check(f"login:{client_host}")
    if wait > 0:
        services.metrics.inc("rate_limited_total")
        raise RateLimited(
            f"Too many sign-in attempts. Wait {wait} seconds.",
            retry_after=wait,
        )

    try:
        raw = await request.body()
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Invalid("Request body must be valid JSON.") from exc

    if not isinstance(payload, dict):
        raise Invalid("Request body must be a JSON object.")

    email = payload.get("email")
    password = payload.get("password")
    if not isinstance(email, str) or not isinstance(password, str):
        raise Invalid("Provide both email and password.")

    user, token, _expires_at = sign_in_with_password(services, email, password)
    log_event("auth_login", user_id=user.id, tenant_id=user.tenant_id)

    response = JSONResponse({"user": _user_payload(user), "token": token}, status_code=200)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=services.settings.session_minutes * 60,
        path="/",
        httponly=True,
        secure=services.settings.is_prod,
        samesite="strict",
    )
    return response


async def logout(request: Request) -> JSONResponse:
    services = request.app.state.services
    user, jti = authenticate_user(request, services)
    now = services.clock()
    with services.db.session(write=True) as conn:
        repo.revoke_session(conn, jti)
        repo.add_audit(conn, user.tenant_id, user.id, "logout", "Signed out", now)
    log_event("auth_logout", user_id=user.id, tenant_id=user.tenant_id)

    response = JSONResponse({"ok": True}, status_code=200)
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return response


async def me(request: Request) -> JSONResponse:
    user = require_user(request)
    return JSONResponse({"user": _user_payload(user)}, status_code=200)


ROUTES = [
    Route("/api/v1/auth/login", login, methods=["POST"], name="auth_login"),
    Route("/api/v1/auth/logout", logout, methods=["POST"], name="auth_logout"),
    Route("/api/v1/auth/me", me, methods=["GET"], name="auth_me"),
]

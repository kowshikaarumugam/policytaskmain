from __future__ import annotations

import json
import uuid

from app import repo
from app.auth import require_admin, require_user
from app.domain import Invalid, NotFound, RateLimited
from app.ingest import SAFE_ID
from app.web import JSONResponse, Request, Route

ALLOWED_TICKET_STATUSES = frozenset({"open", "in_progress", "resolved"})


async def list_tickets(request: Request) -> JSONResponse:
    user = require_user(request)
    services = request.app.state.services
    with services.db.session() as conn:
        rows = repo.list_tickets(conn, user)

    return JSONResponse(
        {
            "version": "v1",
            "tickets": [
                {
                    "id": row["id"],
                    "tenant_id": row["tenant_id"],
                    "user_id": row["user_id"],
                    "subject": row["subject"],
                    "detail": row["detail"],
                    "department": row["department"],
                    "status": row["status"],
                    "created_at": row["created_at"],
                }
                for row in rows
            ],
        },
        status_code=200,
    )


async def create_ticket(request: Request) -> JSONResponse:
    user = require_user(request)
    services = request.app.state.services

    wait = services.rate_limiter.check(f"tickets:{user.tenant_id}:{user.id}")
    if wait > 0:
        services.metrics.inc("rate_limited_total")
        raise RateLimited(
            f"Too many requests. Wait {wait} seconds.",
            retry_after=wait,
        )

    try:
        raw = await request.body()
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Invalid("Request body must be valid JSON.") from exc

    if not isinstance(payload, dict):
        raise Invalid("Request body must be a JSON object.")

    subject = payload.get("subject")
    detail = payload.get("detail")
    department = payload.get("department", user.department or "general")

    if not isinstance(subject, str) or not subject.strip() or len(subject.strip()) > 120:
        raise Invalid("Subject must be 1 to 120 characters.")
    if not isinstance(detail, str) or not detail.strip() or len(detail.strip()) > 2000:
        raise Invalid("Detail must be 1 to 2000 characters.")
    if not isinstance(department, str) or not SAFE_ID.match(department.strip().lower()):
        raise Invalid("Department must be a valid identifier.")

    ticket_id = f"tck-{uuid.uuid4().hex[:8]}"
    now = services.clock()
    clean_dept = department.strip().lower()
    with services.db.session(write=True) as conn:
        repo.add_ticket(
            conn=conn,
            ticket_id=ticket_id,
            tenant_id=user.tenant_id,
            user_id=user.id,
            subject=subject.strip(),
            detail=detail.strip(),
            department=clean_dept,
            now=now,
        )
        repo.add_audit(
            conn,
            user.tenant_id,
            user.id,
            "ticket_created",
            f"{ticket_id}:{clean_dept}",
            now,
        )

    return JSONResponse(
        {
            "version": "v1",
            "ticket": {
                "id": ticket_id,
                "tenant_id": user.tenant_id,
                "user_id": user.id,
                "subject": subject.strip(),
                "detail": detail.strip(),
                "department": clean_dept,
                "status": "open",
                "created_at": now,
            },
        },
        status_code=201,
    )


async def update_ticket_status(request: Request) -> JSONResponse:
    user = require_admin(request)
    services = request.app.state.services
    ticket_id = request.path_params.get("ticket_id", "").strip()
    if not ticket_id:
        raise Invalid("Missing ticket id.")

    try:
        raw = await request.body()
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Invalid("Request body must be valid JSON.") from exc

    if not isinstance(payload, dict):
        raise Invalid("Request body must be a JSON object.")

    new_status = payload.get("status")
    if not isinstance(new_status, str) or new_status not in ALLOWED_TICKET_STATUSES:
        raise Invalid("Status must be one of: open, in_progress, resolved.")

    now = services.clock()
    with services.db.session(write=True) as conn:
        updated = repo.update_ticket_status(conn, user.tenant_id, ticket_id, new_status)
        if not updated:
            raise NotFound("Ticket not found.")
        repo.add_audit(
            conn,
            user.tenant_id,
            user.id,
            "ticket_updated",
            f"{ticket_id}:{new_status}",
            now,
        )

    return JSONResponse({"version": "v1", "id": ticket_id, "status": new_status}, status_code=200)


ROUTES = [
    Route("/api/v1/tickets", list_tickets, methods=["GET"], name="list_tickets"),
    Route("/api/v1/tickets", create_ticket, methods=["POST"], name="create_ticket"),
    Route("/api/v1/tickets/{ticket_id}/status", update_ticket_status, methods=["POST"], name="update_ticket_status"),
]

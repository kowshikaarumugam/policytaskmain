from __future__ import annotations

import json

from app import repo
from app.auth import require_user
from app.domain import Invalid, RateLimited
from app.observability import log_event
from app.web import JSONResponse, Request, Route


async def ask_question(request: Request) -> JSONResponse:
    user = require_user(request)
    services = request.app.state.services

    wait = services.rate_limiter.check(f"ask:{user.tenant_id}:{user.id}")
    if wait > 0:
        services.metrics.inc("rate_limited_total")
        raise RateLimited(
            f"Too many questions. Wait {wait} seconds.",
            retry_after=wait,
        )

    try:
        raw = await request.body()
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Invalid("Request body must be valid JSON.") from exc

    if not isinstance(payload, dict):
        raise Invalid("Request body must be a JSON object.")

    question = payload.get("question")
    if not isinstance(question, str) or not question.strip():
        raise Invalid("Provide a non-empty question.")

    cleaned = question.strip()
    if len(cleaned) > services.settings.max_question_chars:
        raise Invalid(
            f"Question must be {services.settings.max_question_chars} characters or fewer."
        )

    answer = services.rag.ask(user, cleaned)
    log_event(
        "rag_answered",
        tenant_id=user.tenant_id,
        user_id=user.id,
        status=answer.status,
        cached=answer.cached,
    )

    return JSONResponse(
        {
            "version": "v1",
            "status": answer.status,
            "answer": answer.text,
            "citations": [
                {
                    "number": c.number,
                    "doc_id": c.doc_id,
                    "title": c.title,
                    "section": c.section,
                    "excerpt": c.excerpt,
                }
                for c in answer.citations
            ],
            "cached": answer.cached,
            "input_tokens": answer.input_tokens,
            "output_tokens": answer.output_tokens,
            "cost_usd": answer.cost_usd,
            "prompt_version": answer.prompt_version,
            "model": answer.model,
        },
        status_code=200,
    )


async def get_my_data(request: Request) -> JSONResponse:
    user = require_user(request)
    services = request.app.state.services
    with services.db.session() as conn:
        interactions = repo.list_interactions_for_user(conn, user.tenant_id, user.id)
        tickets = repo.list_tickets(conn, user)

    return JSONResponse(
        {
            "version": "v1",
            "user": {
                "id": user.id,
                "tenant_id": user.tenant_id,
                "email": user.email,
                "name": user.name,
                "role": user.role,
                "department": user.department,
            },
            "interactions": [
                {
                    "id": row["id"],
                    "question": row["question"],
                    "status": row["status"],
                    "answer": row["answer"],
                    "cached": bool(row["cached"]),
                    "created_at": row["created_at"],
                }
                for row in interactions
            ],
            "tickets": [
                {
                    "id": row["id"],
                    "subject": row["subject"],
                    "department": row["department"],
                    "status": row["status"],
                    "created_at": row["created_at"],
                }
                for row in tickets
            ],
        },
        status_code=200,
    )


async def delete_my_data(request: Request) -> JSONResponse:
    user = require_user(request)
    services = request.app.state.services
    now = services.clock()
    with services.db.session(write=True) as conn:
        deleted = repo.delete_user_interactions(conn, user.tenant_id, user.id)
        repo.add_audit(
            conn,
            user.tenant_id,
            user.id,
            "my_data_erased",
            f"Deleted {deleted} interaction rows",
            now,
        )
    return JSONResponse({"version": "v1", "deleted_interactions": deleted}, status_code=200)


ROUTES = [
    Route("/api/v1/ask", ask_question, methods=["POST"], name="ask_question"),
    Route("/api/v1/my-data", get_my_data, methods=["GET"], name="get_my_data"),
    Route("/api/v1/my-data", delete_my_data, methods=["DELETE"], name="delete_my_data"),
]

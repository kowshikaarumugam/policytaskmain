from __future__ import annotations

import json

from app import repo
from app.auth import require_admin, require_user
from app.domain import Invalid
from app.ingest import ingest_document
from app.web import JSONResponse, Request, Route


async def list_docs(request: Request) -> JSONResponse:
    user = require_user(request)
    services = request.app.state.services
    with services.db.session() as conn:
        rows = repo.list_documents(conn, user)

    return JSONResponse(
        {
            "version": "v1",
            "documents": [
                {
                    "id": row["id"],
                    "tenant_id": row["tenant_id"],
                    "title": row["title"],
                    "department": row["department"],
                    "version": row["version"],
                    "updated_at": row["updated_at"],
                }
                for row in rows
            ],
        },
        status_code=200,
    )


async def save_doc(request: Request) -> JSONResponse:
    user = require_admin(request)
    services = request.app.state.services

    try:
        raw = await request.body()
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Invalid("Request body must be valid JSON.") from exc

    if not isinstance(payload, dict):
        raise Invalid("Request body must be a JSON object.")

    doc_id = payload.get("id")
    title = payload.get("title")
    department = payload.get("department")
    body = payload.get("body")
    if not all(isinstance(v, str) for v in (doc_id, title, department, body)):
        raise Invalid("Provide id, title, department, and body strings.")

    assert isinstance(doc_id, str)
    assert isinstance(title, str)
    assert isinstance(department, str)
    assert isinstance(body, str)

    status = ingest_document(
        db=services.db,
        embedder=services.embedder,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        doc_id=doc_id.strip().lower(),
        title=title.strip(),
        department=department.strip().lower(),
        body=body,
        now=services.clock(),
    )
    return JSONResponse({"version": "v1", "id": doc_id.strip().lower(), "status": status}, status_code=200)


async def get_audit(request: Request) -> JSONResponse:
    user = require_admin(request)
    services = request.app.state.services
    with services.db.session() as conn:
        chain_valid = repo.verify_audit_chain(conn)
        rows = repo.list_audit_logs(conn, user.tenant_id)

    return JSONResponse(
        {
            "version": "v1",
            "chain_valid": chain_valid,
            "entries": [
                {
                    "seq": row["seq"],
                    "tenant_id": row["tenant_id"],
                    "actor_id": row["actor_id"],
                    "action": row["action"],
                    "detail": row["detail"],
                    "created_at": row["created_at"],
                    "row_hash": row["row_hash"],
                }
                for row in rows
            ],
        },
        status_code=200,
    )


ROUTES = [
    Route("/api/v1/docs", list_docs, methods=["GET"], name="list_docs"),
    Route("/api/v1/docs", save_doc, methods=["POST"], name="save_doc"),
    Route("/api/v1/audit", get_audit, methods=["GET"], name="get_audit"),
]

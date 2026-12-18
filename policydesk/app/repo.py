from __future__ import annotations

import hashlib
import hmac
import json
import sqlite3

from app.domain import Chunk, User

GENESIS_HASH = "0" * 64


def _access_filter(user: User) -> tuple[str, list[str]]:
    """SQL condition that limits documents to what this user may read."""
    if user.role == "admin":
        return "d.tenant_id = ?", [user.tenant_id]
    departments = sorted(user.readable_departments())
    if not departments:
        return "1 = 0", []
    marks = ",".join("?" for _ in departments)  # only question marks go into SQL
    return f"d.tenant_id = ? AND d.department IN ({marks})", [user.tenant_id, *departments]


def _row_to_user(row: sqlite3.Row) -> User:
    extra_raw = row["extra_departments"]
    extra_list = json.loads(extra_raw) if extra_raw else []
    return User(
        id=row["id"],
        tenant_id=row["tenant_id"],
        email=row["email"],
        name=row["name"],
        role=row["role"],
        department=row["department"],
        extra_departments=tuple(str(item) for item in extra_list),
    )


def _compute_audit_hash(
    prev_hash: str,
    tenant_id: str,
    actor_id: str,
    action: str,
    detail: str,
    created_at: float,
) -> str:
    payload = json.dumps(
        [prev_hash, tenant_id, actor_id, action, detail, f"{float(created_at):.6f}"],
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def add_tenant(conn: sqlite3.Connection, tenant_id: str, name: str) -> None:
    conn.execute(
        "INSERT INTO tenants (id, name) VALUES (?, ?)",
        (tenant_id, name),
    )


def add_user(conn: sqlite3.Connection, user: User, password_hash: str) -> None:
    conn.execute(
        """
        INSERT INTO users (
            id, tenant_id, email, name, role, department, extra_departments, password_hash
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user.id,
            user.tenant_id,
            user.email.strip().lower(),
            user.name,
            user.role,
            user.department,
            json.dumps(list(user.extra_departments)),
            password_hash,
        ),
    )


def get_user(conn: sqlite3.Connection, user_id: str) -> User | None:
    row = conn.execute(
        """
        SELECT id, tenant_id, email, name, role, department, extra_departments
        FROM users
        WHERE id = ?
        """,
        (user_id,),
    ).fetchone()
    if row is None:
        return None
    return _row_to_user(row)


def get_login_row(conn: sqlite3.Connection, email: str) -> tuple[User, sqlite3.Row] | None:
    row = conn.execute(
        """
        SELECT id, tenant_id, email, name, role, department, extra_departments,
               password_hash, failed_attempts, locked_until
        FROM users
        WHERE email = ?
        """,
        (email.strip().lower(),),
    ).fetchone()
    if row is None:
        return None
    return _row_to_user(row), row


def set_login_state(
    conn: sqlite3.Connection, user_id: str, failed: int, locked_until: float
) -> None:
    conn.execute(
        """
        UPDATE users
        SET failed_attempts = ?, locked_until = ?
        WHERE id = ?
        """,
        (failed, locked_until, user_id),
    )


def add_document(
    conn: sqlite3.Connection,
    tenant_id: str,
    doc_id: str,
    title: str,
    department: str,
    version: int = 1,
    content_hash: str = "",
    updated_at: float = 0.0,
) -> None:
    conn.execute(
        """
        INSERT INTO documents (tenant_id, id, title, department, version, content_hash, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (tenant_id, doc_id, title, department, version, content_hash, updated_at),
    )


def add_chunk(
    conn: sqlite3.Connection,
    tenant_id: str,
    doc_id: str,
    section: str,
    text: str,
    embed_model: str,
    embedding: list[float],
) -> None:
    conn.execute(
        """
        INSERT INTO chunks (
            tenant_id, doc_id, section, text, embedding, embed_model
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            tenant_id,
            doc_id,
            section,
            text,
            json.dumps(embedding),
            embed_model,
        ),
    )


def list_documents(conn: sqlite3.Connection, user: User) -> list[sqlite3.Row]:
    where_sql, params = _access_filter(user)
    return conn.execute(
        f"""
        SELECT d.tenant_id, d.id, d.title, d.department, d.version, d.content_hash, d.updated_at
        FROM documents d
        WHERE {where_sql}
        ORDER BY d.id
        """,
        params,
    ).fetchall()


def readable_chunks(conn: sqlite3.Connection, user: User, embed_model: str) -> list[Chunk]:
    where_sql, params = _access_filter(user)
    rows = conn.execute(
        f"""
        SELECT c.id, c.tenant_id, c.doc_id, d.title, d.department,
               c.section, c.text, c.embedding
        FROM chunks c
        JOIN documents d
          ON d.tenant_id = c.tenant_id AND d.id = c.doc_id
        WHERE c.tenant_id = ? AND c.embed_model = ? AND ({where_sql})
        ORDER BY c.doc_id, c.id
        """,
        [user.tenant_id, embed_model, *params],
    ).fetchall()

    return [
        Chunk(
            id=int(row["id"]),
            tenant_id=row["tenant_id"],
            document_id=row["doc_id"],
            title=row["title"],
            department=row["department"],
            section=row["section"],
            text=row["text"],
            embedding=tuple(float(v) for v in json.loads(row["embedding"])),
        )
        for row in rows
    ]


def corpus_version(conn: sqlite3.Connection, tenant_id: str) -> str:
    rows = conn.execute(
        """
        SELECT id, department, title, version, content_hash, updated_at
        FROM documents
        WHERE tenant_id = ?
        ORDER BY id
        """,
        (tenant_id,),
    ).fetchall()
    snapshot = [
        [
            row["id"],
            row["department"],
            row["title"],
            int(row["version"]),
            row["content_hash"],
            f"{float(row['updated_at']):.6f}",
        ]
        for row in rows
    ]
    encoded = json.dumps(snapshot, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:16]


def add_audit(
    conn: sqlite3.Connection,
    tenant_id: str,
    actor_id: str,
    action: str,
    detail: str,
    now: float,
) -> None:
    last = conn.execute(
        "SELECT row_hash FROM audit_log ORDER BY seq DESC LIMIT 1"
    ).fetchone()
    prev_hash = last["row_hash"] if last is not None else GENESIS_HASH
    row_hash = _compute_audit_hash(prev_hash, tenant_id, actor_id, action, detail, now)
    conn.execute(
        """
        INSERT INTO audit_log (
            tenant_id, actor_id, action, detail, created_at, prev_hash, row_hash
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (tenant_id, actor_id, action, detail, float(now), prev_hash, row_hash),
    )


def verify_audit_chain(conn: sqlite3.Connection) -> bool:
    rows = conn.execute(
        """
        SELECT seq, tenant_id, actor_id, action, detail, created_at, prev_hash, row_hash
        FROM audit_log
        ORDER BY seq ASC
        """
    ).fetchall()

    expected_prev = GENESIS_HASH
    for row in rows:
        if not hmac.compare_digest(row["prev_hash"], expected_prev):
            return False
        expected_hash = _compute_audit_hash(
            row["prev_hash"],
            row["tenant_id"],
            row["actor_id"],
            row["action"],
            row["detail"],
            row["created_at"],
        )
        if not hmac.compare_digest(row["row_hash"], expected_hash):
            return False
        expected_prev = row["row_hash"]
    return True


def add_interaction(
    conn: sqlite3.Connection,
    interaction_id: str,
    tenant_id: str,
    user_id: str,
    question: str,
    answer: object,
    now: float,
) -> None:
    citations_json = json.dumps(
        [
            {
                "number": c.number,
                "doc_id": c.doc_id,
                "title": c.title,
                "section": c.section,
            }
            for c in getattr(answer, "citations", ())
        ]
    )
    conn.execute(
        """
        INSERT INTO interactions (
            id, tenant_id, user_id, question, status, answer, citations,
            prompt_version, model, input_tokens, output_tokens, cost_usd, cached, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            interaction_id,
            tenant_id,
            user_id,
            question,
            answer.status,
            answer.text,
            citations_json,
            getattr(answer, "prompt_version", ""),
            getattr(answer, "model", ""),
            int(getattr(answer, "input_tokens", 0)),
            int(getattr(answer, "output_tokens", 0)),
            float(getattr(answer, "cost_usd", 0.0)),
            1 if getattr(answer, "cached", False) else 0,
            float(now),
        ),
    )


def add_session(
    conn: sqlite3.Connection,
    jti: str,
    user_id: str,
    tenant_id: str,
    expires_at: float,
    now: float,
) -> None:
    conn.execute(
        """
        INSERT INTO sessions (jti, user_id, tenant_id, expires_at, revoked, created_at)
        VALUES (?, ?, ?, ?, 0, ?)
        """,
        (jti, user_id, tenant_id, float(expires_at), float(now)),
    )


def is_session_active(conn: sqlite3.Connection, jti: str, now: float) -> bool:
    row = conn.execute(
        """
        SELECT expires_at, revoked
        FROM sessions
        WHERE jti = ?
        """,
        (jti,),
    ).fetchone()
    if row is None:
        return False
    if int(row["revoked"]) != 0:
        return False
    return float(row["expires_at"]) > float(now)


def revoke_session(conn: sqlite3.Connection, jti: str) -> None:
    conn.execute("UPDATE sessions SET revoked = 1 WHERE jti = ?", (jti,))


def add_ticket(
    conn: sqlite3.Connection,
    ticket_id: str,
    tenant_id: str,
    user_id: str,
    subject: str,
    detail: str,
    department: str,
    now: float,
) -> None:
    conn.execute(
        """
        INSERT INTO tickets (id, tenant_id, user_id, subject, detail, department, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, 'open', ?)
        """,
        (ticket_id, tenant_id, user_id, subject, detail, department, float(now)),
    )


def list_tickets(conn: sqlite3.Connection, user: User) -> list[sqlite3.Row]:
    if user.role == "admin":
        return conn.execute(
            """
            SELECT id, tenant_id, user_id, subject, detail, department, status, created_at
            FROM tickets
            WHERE tenant_id = ?
            ORDER BY created_at DESC, id DESC
            """,
            (user.tenant_id,),
        ).fetchall()
    return conn.execute(
        """
        SELECT id, tenant_id, user_id, subject, detail, department, status, created_at
        FROM tickets
        WHERE tenant_id = ? AND user_id = ?
        ORDER BY created_at DESC, id DESC
        """,
        (user.tenant_id, user.id),
    ).fetchall()


def update_ticket_status(
    conn: sqlite3.Connection, tenant_id: str, ticket_id: str, status: str
) -> bool:
    cursor = conn.execute(
        """
        UPDATE tickets
        SET status = ?
        WHERE tenant_id = ? AND id = ?
        """,
        (status, tenant_id, ticket_id),
    )
    return cursor.rowcount > 0


def list_audit_logs(
    conn: sqlite3.Connection, tenant_id: str, limit: int = 50
) -> list[sqlite3.Row]:
    safe_limit = max(1, min(int(limit), 200))
    return conn.execute(
        """
        SELECT seq, tenant_id, actor_id, action, detail, created_at, prev_hash, row_hash
        FROM audit_log
        WHERE tenant_id = ?
        ORDER BY seq DESC
        LIMIT ?
        """,
        (tenant_id, safe_limit),
    ).fetchall()


def list_interactions_for_user(
    conn: sqlite3.Connection, tenant_id: str, user_id: str, limit: int = 25
) -> list[sqlite3.Row]:
    safe_limit = max(1, min(int(limit), 100))
    return conn.execute(
        """
        SELECT id, tenant_id, user_id, question, status, answer, citations,
               prompt_version, model, input_tokens, output_tokens, cost_usd, cached, created_at
        FROM interactions
        WHERE tenant_id = ? AND user_id = ?
        ORDER BY created_at DESC, id DESC
        LIMIT ?
        """,
        (tenant_id, user_id, safe_limit),
    ).fetchall()


def delete_user_interactions(
    conn: sqlite3.Connection, tenant_id: str, user_id: str
) -> int:
    cursor = conn.execute(
        "DELETE FROM interactions WHERE tenant_id = ? AND user_id = ?",
        (tenant_id, user_id),
    )
    return int(cursor.rowcount)

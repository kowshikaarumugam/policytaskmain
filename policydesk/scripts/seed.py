from __future__ import annotations

import hashlib
import time
from pathlib import Path

from app import repo
from app.config import load_settings
from app.db import Database
from app.domain import User
from app.embeddings import OfflineEmbedder
from app.ingest import ingest_document, parse_front_matter

BASE_DIR = Path(__file__).resolve().parent.parent
DOCS_DIR = BASE_DIR / "data" / "docs"

DEFAULT_USERS = [
    (
        User(
            id="u-asha",
            tenant_id="acme",
            email="asha@acme.example",
            name="Asha",
            role="employee",
            department="engineering",
        ),
        "asha-dev-password",
    ),
    (
        User(
            id="u-ravi",
            tenant_id="acme",
            email="ravi@acme.example",
            name="Ravi",
            role="admin",
            department="hr",
        ),
        "ravi-dev-password",
    ),
]


def _hash_seed_password(password: str) -> str:
    salt = b"policydesk-seed-v1"
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1).hex()


def seed_all(db_path: str | None = None, docs_dir: Path = DOCS_DIR) -> tuple[int, int]:
    settings = load_settings()
    resolved_db = db_path or str(BASE_DIR / settings.database_path)
    db = Database(resolved_db)
    db.migrate()
    embedder = OfflineEmbedder()
    now = time.time()

    users_added = 0
    docs_saved = 0

    try:
        with db.session(write=True) as conn:
            tenant_row = conn.execute(
                "SELECT id FROM tenants WHERE id = ?", ("acme",)
            ).fetchone()
            if tenant_row is None:
                repo.add_tenant(conn, "acme", "Acme Corp")

            for user, raw_password in DEFAULT_USERS:
                existing = repo.get_user(conn, user.id)
                if existing is None:
                    repo.add_user(conn, user, _hash_seed_password(raw_password))
                    users_added += 1

        if docs_dir.exists():
            for tenant_dir in sorted(p for p in docs_dir.iterdir() if p.is_dir()):
                tenant_id = tenant_dir.name
                with db.session(write=True) as conn:
                    if conn.execute("SELECT id FROM tenants WHERE id = ?", (tenant_id,)).fetchone() is None:
                        repo.add_tenant(conn, tenant_id, tenant_id.title())

                for md_path in sorted(tenant_dir.glob("*.md")):
                    raw = md_path.read_text(encoding="utf-8")
                    meta, body = parse_front_matter(raw)
                    doc_id = meta.get("id", md_path.stem.lower())
                    title = meta.get("title", md_path.stem.replace("-", " ").title())
                    department = meta.get("department", "general").lower()
                    status = ingest_document(
                        db=db,
                        embedder=embedder,
                        tenant_id=tenant_id,
                        actor_id="seed",
                        doc_id=doc_id,
                        title=title,
                        department=department,
                        body=body,
                        now=now,
                    )
                    if status in {"created", "updated"}:
                        docs_saved += 1
    finally:
        db.close()

    return users_added, docs_saved


def main() -> None:
    users_added, docs_saved = seed_all()
    print(f"Added {users_added} users and saved {docs_saved} documents.")


if __name__ == "__main__":
    main()

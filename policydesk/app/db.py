from __future__ import annotations

import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

MIGRATIONS = Path(__file__).parent / "migrations"


def _split_sql_statements(sql: str) -> list[str]:
    """Split a migration file into individual executable SQL statements."""
    cleaned_lines: list[str] = []
    for line in sql.splitlines():
        stripped = line.strip()
        if stripped.startswith("--"):
            continue
        cleaned_lines.append(line)
    cleaned_sql = "\n".join(cleaned_lines)

    statements: list[str] = []
    buffer: list[str] = []
    for chunk in cleaned_sql.splitlines(keepends=True):
        buffer.append(chunk)
        candidate = "".join(buffer).strip()
        if candidate and sqlite3.complete_statement(candidate):
            statements.append(candidate)
            buffer.clear()

    tail = "".join(buffer).strip()
    if tail:
        statements.append(tail)
    return statements


class Database:
    def __init__(self, path: str) -> None:
        self.path = path
        self._uri = False
        self._keeper: sqlite3.Connection | None = None

        if path == ":memory:":
            # Use a unique named shared in-memory DB so separate session() calls
            # share state while still closing per-session connections cleanly.
            self.path = f"file:policydesk_{uuid.uuid4().hex}?mode=memory&cache=shared"
            self._uri = True
            self._keeper = self._connect()
        elif path.startswith("file:"):
            self._uri = True
        else:
            Path(path).parent.mkdir(parents=True, exist_ok=True)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            self.path,
            uri=self._uri,
            isolation_level=None,
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")
        if not self._uri:
            conn.execute("PRAGMA journal_mode = WAL")
        return conn

    def close(self) -> None:
        if self._keeper is not None:
            self._keeper.close()
            self._keeper = None

    @contextmanager
    def session(self, write: bool = False) -> Iterator[sqlite3.Connection]:
        """Commit if the block succeeds, roll back if it raises."""
        conn = self._connect()
        try:
            # IMMEDIATE takes the write lock now, so two writers cannot deadlock.
            conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield conn
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    def migrate(self) -> list[str]:
        """Apply pending SQL migrations atomically and idempotently."""
        if not MIGRATIONS.exists():
            return []

        migration_files = sorted(MIGRATIONS.glob("*.sql"))
        applied_now: list[str] = []

        with self.session(write=True) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version    TEXT PRIMARY KEY,
                    applied_at TEXT NOT NULL DEFAULT (datetime('now'))
                )
                """
            )
            already_applied = {
                row["version"]
                for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
            }

            for migration_file in migration_files:
                version = migration_file.name
                if version in already_applied:
                    continue
                sql = migration_file.read_text(encoding="utf-8")
                for stmt in _split_sql_statements(sql):
                    conn.execute(stmt)
                conn.execute(
                    "INSERT INTO schema_migrations (version) VALUES (?)",
                    (version,),
                )
                applied_now.append(version)

        return applied_now

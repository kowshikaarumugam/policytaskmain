from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from app.config import Settings


def cost_usd(input_tokens: int, output_tokens: int, settings: Settings) -> float:
    """Calculate estimated USD spend from input and output token counts."""
    in_cost = (max(0, input_tokens) / 1_000_000.0) * settings.price_input_per_million
    out_cost = (max(0, output_tokens) / 1_000_000.0) * settings.price_output_per_million
    return in_cost + out_cost


def month_start(now: float) -> float:
    """Return the UTC Unix timestamp for the first second of the current month."""
    dt = datetime.fromtimestamp(now, tz=timezone.utc)
    start = dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return start.timestamp()


def tokens_this_month(conn: sqlite3.Connection, tenant_id: str, now: float) -> int:
    """Sum input + output tokens consumed by a tenant since the start of the month."""
    start = month_start(now)
    row = conn.execute(
        """
        SELECT COALESCE(SUM(input_tokens + output_tokens), 0) AS total
        FROM interactions
        WHERE tenant_id = ? AND created_at >= ?
        """,
        (tenant_id, start),
    ).fetchone()
    return int(row["total"]) if row is not None else 0

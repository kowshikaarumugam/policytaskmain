from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

from app.cache import TTLCache
from app.config import Settings, load_settings
from app.db import Database
from app.embeddings import OfflineEmbedder
from app.observability import MetricsRegistry
from app.ports import ChatModel, Embedder
from app.providers import build_chat_model
from app.rag import RagService
from app.ratelimit import RateLimiter


@dataclass
class Services:
    """Composition root holding shared application dependencies."""

    settings: Settings
    db: Database
    embedder: Embedder
    model: ChatModel
    cache: TTLCache
    rag: RagService
    rate_limiter: RateLimiter
    login_limiter: RateLimiter
    metrics: MetricsRegistry
    clock: Callable[[], float] = time.time
    mono_clock: Callable[[], float] = time.monotonic

    def close(self) -> None:
        self.db.close()


def build_services(
    settings: Settings | None = None,
    *,
    clock: Callable[[], float] = time.time,
    mono_clock: Callable[[], float] = time.monotonic,
    chat_model: ChatModel | None = None,
    embedder: Embedder | None = None,
) -> Services:
    cfg = settings or load_settings()
    db = Database(cfg.database_path)
    db.migrate()

    resolved_embedder = embedder or OfflineEmbedder()
    resolved_model = chat_model or build_chat_model(cfg)
    cache = TTLCache(ttl_seconds=cfg.cache_ttl_seconds, clock=clock)
    rag = RagService(
        db=db,
        embedder=resolved_embedder,
        model=resolved_model,
        cache=cache,
        settings=cfg,
        clock=clock,
    )
    rate_limiter = RateLimiter(cfg.rate_limit_per_minute, clock=mono_clock)
    login_limiter = RateLimiter(cfg.login_limit_per_minute, clock=mono_clock)
    metrics = MetricsRegistry()

    return Services(
        settings=cfg,
        db=db,
        embedder=resolved_embedder,
        model=resolved_model,
        cache=cache,
        rag=rag,
        rate_limiter=rate_limiter,
        login_limiter=login_limiter,
        metrics=metrics,
        clock=clock,
        mono_clock=mono_clock,
    )

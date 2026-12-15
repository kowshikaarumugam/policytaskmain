from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

DEV_ONLY_SECRET = "dev-only-secret-change-me-before-production"
MIN_PROD_SECRET_LEN = 32


@dataclass(frozen=True)
class Settings:
    env: str = "dev"
    secret_key: str = DEV_ONLY_SECRET
    database_path: str = "var/policydesk.db"
    llm_provider: str = "offline"
    llm_api_key: str = ""
    llm_model: str = "gemini-3.5-flash-lite"
    llm_api_url: str = ""
    embedding_provider: str = "offline"
    embedding_model: str = "gemini-embedding-2"
    price_input_per_million: float = 0.3
    price_output_per_million: float = 2.5
    monthly_token_budget: int = 2000000
    rate_limit_per_minute: int = 30
    login_limit_per_minute: int = 10
    session_minutes: int = 30
    max_question_chars: int = 500
    max_body_bytes: int = 64000
    cache_ttl_seconds: int = 300
    metrics_token: str = ""
    offline_delay_ms: int = 0

    @property
    def is_prod(self) -> bool:
        return self.env.strip().lower() in {"prod", "production"}


def _get_int(source: Mapping[str, str], key: str, default: int) -> int:
    raw = source.get(key)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"{key} must be an integer, got {raw!r}") from exc


def _get_float(source: Mapping[str, str], key: str, default: float) -> float:
    raw = source.get(key)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw.strip())
    except ValueError as exc:
        raise ValueError(f"{key} must be a number, got {raw!r}") from exc


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    source = os.environ if env is None else env

    settings = Settings(
        env=(source.get("ENV") or "dev").strip().lower(),
        secret_key=source.get("SECRET_KEY") or DEV_ONLY_SECRET,
        database_path=(source.get("DATABASE_PATH") or "var/policydesk.db").strip(),
        llm_provider=(source.get("LLM_PROVIDER") or "offline").strip().lower(),
        llm_api_key=(source.get("LLM_API_KEY") or "").strip(),
        llm_model=(source.get("LLM_MODEL") or "gemini-3.5-flash-lite").strip(),
        llm_api_url=(source.get("LLM_API_URL") or "").strip(),
        embedding_provider=(source.get("EMBEDDING_PROVIDER") or "offline").strip().lower(),
        embedding_model=(source.get("EMBEDDING_MODEL") or "gemini-embedding-2").strip(),
        price_input_per_million=_get_float(source, "PRICE_INPUT_PER_MILLION", 0.3),
        price_output_per_million=_get_float(source, "PRICE_OUTPUT_PER_MILLION", 2.5),
        monthly_token_budget=_get_int(source, "MONTHLY_TOKEN_BUDGET", 2000000),
        rate_limit_per_minute=_get_int(source, "RATE_LIMIT_PER_MINUTE", 30),
        login_limit_per_minute=_get_int(source, "LOGIN_LIMIT_PER_MINUTE", 10),
        session_minutes=_get_int(source, "SESSION_MINUTES", 30),
        max_question_chars=_get_int(source, "MAX_QUESTION_CHARS", 500),
        max_body_bytes=_get_int(source, "MAX_BODY_BYTES", 64000),
        cache_ttl_seconds=_get_int(source, "CACHE_TTL_SECONDS", 300),
        metrics_token=(source.get("METRICS_TOKEN") or "").strip(),
        offline_delay_ms=_get_int(source, "OFFLINE_DELAY_MS", 0),
    )

    if settings.is_prod and (
        not settings.secret_key
        or settings.secret_key == DEV_ONLY_SECRET
        or len(settings.secret_key) < MIN_PROD_SECRET_LEN
    ):
        raise ValueError(
            "Production requires a strong SECRET_KEY (at least 32 characters, not DEV_ONLY_SECRET)."
        )

    if (
        settings.llm_provider != "offline" or settings.embedding_provider != "offline"
    ) and not settings.llm_api_key:
        raise ValueError(
            "Real LLM or embedding provider requires a non-empty LLM_API_KEY."
        )

    return settings

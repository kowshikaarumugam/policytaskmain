from __future__ import annotations

import contextvars
import json
import logging
import re
import threading
import time
import uuid
from typing import Any

_REQUEST_ID: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="")
_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
_SENSITIVE_KEYS = frozenset(
    {
        "password",
        "password_hash",
        "secret",
        "secret_key",
        "token",
        "api_key",
        "llm_api_key",
        "authorization",
        "cookie",
        "set-cookie",
    }
)

_logger = logging.getLogger("policydesk")


def get_request_id() -> str:
    return _REQUEST_ID.get()


def set_request_id(value: str) -> contextvars.Token[str]:
    return _REQUEST_ID.set(value)


def reset_request_id(token: contextvars.Token[str]) -> None:
    _REQUEST_ID.reset(token)


def resolve_request_id(candidate: str | None = None) -> str:
    if candidate:
        trimmed = candidate.strip()
        if _SAFE_REQUEST_ID_RE.match(trimmed):
            return trimmed
    return uuid.uuid4().hex[:16]


def _sanitize_fields(fields: dict[str, Any]) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}
    for key, value in fields.items():
        if key.lower() in _SENSITIVE_KEYS:
            cleaned[key] = "[REDACTED]"
        else:
            cleaned[key] = value
    return cleaned


def log_event(event: str, level: int = logging.INFO, **fields: Any) -> str:
    payload = {
        "ts": round(time.time(), 3),
        "event": event,
        "request_id": get_request_id() or None,
        **_sanitize_fields(fields),
    }
    line = json.dumps(payload, separators=(",", ":"), default=str)
    _logger.log(level, line)
    return line


class MetricsRegistry:
    """Thread-safe in-memory counters for API gateway observability."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: dict[str, int] = {
            "requests_total": 0,
            "errors_total": 0,
            "rate_limited_total": 0,
            "csrf_rejected_total": 0,
            "auth_failures_total": 0,
        }

    def inc(self, name: str, delta: int = 1) -> None:
        with self._lock:
            self._counters[name] = self._counters.get(name, 0) + delta

    def snapshot(self) -> dict[str, int]:
        with self._lock:
            return dict(self._counters)

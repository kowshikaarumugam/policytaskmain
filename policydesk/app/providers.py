from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

from app.config import Settings
from app.domain import Completion, Hit, ProviderError
from app.ports import ChatModel
from app.resilience import CircuitBreaker, retry

RETRYABLE_STATUS_CODES = frozenset({408, 429, 500, 502, 503, 504})


def _validate_http_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ProviderError("Provider API URL must be a valid http/https URL.", retryable=False, status=400)
    return url


def _post_json(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str],
    timeout_seconds: float = 15.0,
) -> dict[str, Any]:
    target = _validate_http_url(url)
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        target,
        data=body,
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw)
    except urllib.error.HTTPError as exc:
        retryable = exc.code in RETRYABLE_STATUS_CODES
        raise ProviderError(
            f"Provider returned HTTP {exc.code}.",
            retryable=retryable,
            status=exc.code,
        ) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ProviderError(
            f"Provider connection failed: {exc}",
            retryable=True,
            status=503,
        ) from exc
    except json.JSONDecodeError as exc:
        raise ProviderError("Provider returned invalid JSON.", retryable=False, status=502) from exc


class OfflineModel:
    """Deterministic local ChatModel for tests and zero-cost development."""

    name = "offline"

    def __init__(self, delay_ms: int = 0) -> None:
        self.delay_ms = delay_ms

    def complete(self, system: str, user: str) -> Completion:
        _ = system
        if self.delay_ms > 0:
            time.sleep(self.delay_ms / 1000.0)
        lines = [line.strip() for line in user.splitlines() if line.strip()]
        snippet = lines[-1] if lines else "No context provided."
        text = f"Offline policy summary: {snippet}"
        return Completion(
            text=text,
            input_tokens=max(1, len(user.split())),
            output_tokens=max(1, len(text.split())),
            model=self.name,
        )


class GeminiModel:
    """Adapter for Google Gemini generateContent REST API."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-3.5-flash-lite",
        api_url: str = "",
        timeout_seconds: float = 15.0,
        transport: Callable[[str, dict[str, Any], dict[str, str], float], dict[str, Any]] = _post_json,
    ) -> None:
        if not api_key.strip():
            raise ProviderError("Missing Gemini API key.", retryable=False, status=401)
        self.name = model
        self._api_key = api_key.strip()
        self._url = (
            api_url.strip()
            or f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        )
        self._timeout = timeout_seconds
        self._transport = transport

    def complete(self, system: str, user: str) -> Completion:
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
        }
        data = self._transport(
            self._url,
            payload,
            {"x-goog-api-key": self._api_key},
            self._timeout,
        )
        candidates = data.get("candidates") or []
        parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
        text = "".join(str(part.get("text", "")) for part in parts).strip()
        if not text:
            raise ProviderError("Gemini returned an empty completion.", retryable=True, status=502)

        usage = data.get("usageMetadata") or {}
        input_tokens = int(usage.get("promptTokenCount", 0))
        candidate_tokens = int(usage.get("candidatesTokenCount", 0))
        # Thinking tokens are counted in output_tokens because reasoning models bill
        # internal thinking tokens against output cost and monthly token budgets.
        thinking_tokens = int(usage.get("thoughtsTokenCount", 0))
        return Completion(
            text=text,
            input_tokens=input_tokens,
            output_tokens=candidate_tokens + thinking_tokens,
            model=self.name,
        )


class OpenAIModel:
    """Adapter for OpenAI-compatible chat completions APIs (e.g., Groq, OpenAI)."""

    def __init__(
        self,
        api_key: str,
        model: str = "openai/gpt-oss-20b",
        api_url: str = "https://api.openai.com/v1/chat/completions",
        timeout_seconds: float = 15.0,
        transport: Callable[[str, dict[str, Any], dict[str, str], float], dict[str, Any]] = _post_json,
    ) -> None:
        if not api_key.strip():
            raise ProviderError("Missing OpenAI-compatible API key.", retryable=False, status=401)
        self.name = model
        self._api_key = api_key.strip()
        self._url = api_url.strip() or "https://api.openai.com/v1/chat/completions"
        self._timeout = timeout_seconds
        self._transport = transport

    def complete(self, system: str, user: str) -> Completion:
        payload = {
            "model": self.name,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        data = self._transport(
            self._url,
            payload,
            {"Authorization": f"Bearer {self._api_key}"},
            self._timeout,
        )
        choices = data.get("choices") or []
        text = str(choices[0].get("message", {}).get("content", "")).strip() if choices else ""
        if not text:
            raise ProviderError("Provider returned an empty completion.", retryable=True, status=502)

        usage = data.get("usage") or {}
        return Completion(
            text=text,
            input_tokens=int(usage.get("prompt_tokens", 0)),
            output_tokens=int(usage.get("completion_tokens", 0)),
            model=self.name,
        )


class ResilientModel:
    """Decorator: adds retries and a circuit breaker to any ChatModel."""

    def __init__(
        self,
        inner: ChatModel,
        breaker: CircuitBreaker | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.inner = inner
        self.name = inner.name
        self.breaker = breaker or CircuitBreaker()
        self.sleep = sleep

    def complete(self, system: str, user: str) -> Completion:
        return self.breaker.call(
            lambda: retry(
                lambda: self.inner.complete(system, user), attempts=2, sleep=self.sleep
            )
        )


def build_chat_model(
    settings: Settings,
    breaker: CircuitBreaker | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> ChatModel:
    provider = settings.llm_provider.strip().lower()
    if provider == "offline":
        inner: ChatModel = OfflineModel(delay_ms=settings.offline_delay_ms)
    elif provider == "gemini":
        inner = GeminiModel(
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            api_url=settings.llm_api_url,
        )
    elif provider == "openai":
        inner = OpenAIModel(
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            api_url=settings.llm_api_url or "https://api.openai.com/v1/chat/completions",
        )
    else:
        raise ProviderError(f"Unsupported LLM provider: {provider}", retryable=False, status=400)
    return ResilientModel(inner, breaker=breaker, sleep=sleep)


def degraded_response(hits: list[Hit]) -> dict[str, Any]:
    """Return retrieved passages directly when the LLM provider is unavailable."""
    passages = " ".join(
        f"[{idx}] {hit.chunk.text}" for idx, hit in enumerate(hits[:3], start=1)
    )
    if not passages:
        passages = "No matching policy passages found."
    return {
        "status": "degraded",
        "text": f"The AI service is not available. Closest passages: {passages} ({min(len(hits), 3)} passages shown)",
        "input_tokens": 0,
        "output_tokens": 0,
    }

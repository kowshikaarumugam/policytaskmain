import io
import json
import threading
import unittest
import urllib.error
from typing import Any

from app.config import Settings
from app.domain import Chunk, Completion, Hit, ProviderError
from app.providers import (
    GeminiModel,
    OfflineModel,
    OpenAIModel,
    ResilientModel,
    build_chat_model,
    degraded_response,
)
from app.resilience import CircuitBreaker, retry


class FakeClock:
    def __init__(self, now: float = 100.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class FlakyModel:
    name = "flaky"

    def __init__(self, outcomes: list[Completion | Exception]) -> None:
        self._outcomes = list(outcomes)
        self.calls = 0

    def complete(self, system: str, user: str) -> Completion:
        _ = (system, user)
        self.calls += 1
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class ProvidersAndResilienceTest(unittest.TestCase):
    def test_retry_succeeds_after_transient_error_with_backoff(self) -> None:
        sleeps: list[float] = []
        attempts = {"n": 0}

        def work() -> str:
            attempts["n"] += 1
            if attempts["n"] < 3:
                raise ProviderError("429 rate limit", retryable=True, status=429)
            return "ok"

        result = retry(work, attempts=3, base_delay=1.0, sleep=sleeps.append)
        self.assertEqual(result, "ok")
        self.assertEqual(attempts["n"], 3)
        self.assertEqual(len(sleeps), 2)
        self.assertTrue(0.5 <= sleeps[0] <= 1.5)
        self.assertTrue(1.0 <= sleeps[1] <= 3.0)

    def test_retry_does_not_retry_non_retryable_error(self) -> None:
        sleeps: list[float] = []
        attempts = {"n": 0}

        def work() -> str:
            attempts["n"] += 1
            raise ProviderError("401 unauthorized", retryable=False, status=401)

        with self.assertRaises(ProviderError):
            retry(work, attempts=3, sleep=sleeps.append)
        self.assertEqual(attempts["n"], 1)
        self.assertEqual(sleeps, [])

    def test_retry_raises_after_exhausting_attempts(self) -> None:
        sleeps: list[float] = []

        def always_fail() -> str:
            raise ProviderError("500 internal error", retryable=True, status=500)

        with self.assertRaises(ProviderError):
            retry(always_fail, attempts=3, base_delay=0.2, sleep=sleeps.append)
        self.assertEqual(len(sleeps), 2)

    def test_circuit_breaker_opens_after_threshold_and_blocks(self) -> None:
        clock = FakeClock()
        breaker = CircuitBreaker(failure_threshold=3, reset_seconds=30.0, clock=clock)

        for _ in range(3):
            with self.assertRaises(ProviderError):
                breaker.call(lambda: (_ for _ in ()).throw(ProviderError("timeout", retryable=True)))

        self.assertEqual(breaker.state, "open")
        ran = {"yes": False}
        with self.assertRaises(ProviderError) as ctx:
            breaker.call(lambda: ran.__setitem__("yes", True))
        self.assertFalse(ctx.exception.retryable)
        self.assertFalse(ran["yes"])

    def test_circuit_breaker_half_open_success_closes(self) -> None:
        clock = FakeClock()
        breaker = CircuitBreaker(failure_threshold=2, reset_seconds=10.0, clock=clock)

        for _ in range(2):
            with self.assertRaises(ProviderError):
                breaker.call(lambda: (_ for _ in ()).throw(ProviderError("down", retryable=True)))
        self.assertEqual(breaker.state, "open")

        clock.advance(10.0)
        self.assertEqual(breaker.state, "half-open")
        self.assertEqual(breaker.call(lambda: "recovered"), "recovered")
        self.assertEqual(breaker.state, "closed")

    def test_circuit_breaker_half_open_failure_reopens(self) -> None:
        clock = FakeClock()
        breaker = CircuitBreaker(failure_threshold=2, reset_seconds=10.0, clock=clock)

        for _ in range(2):
            with self.assertRaises(ProviderError):
                breaker.call(lambda: (_ for _ in ()).throw(ProviderError("down", retryable=True)))

        clock.advance(10.0)
        self.assertEqual(breaker.state, "half-open")
        with self.assertRaises(ProviderError):
            breaker.call(lambda: (_ for _ in ()).throw(ProviderError("still down", retryable=True)))
        self.assertEqual(breaker.state, "open")

    def test_circuit_breaker_allows_only_one_half_open_trial(self) -> None:
        clock = FakeClock()
        breaker = CircuitBreaker(failure_threshold=1, reset_seconds=5.0, clock=clock)
        with self.assertRaises(ProviderError):
            breaker.call(lambda: (_ for _ in ()).throw(ProviderError("down", retryable=True)))

        clock.advance(5.0)
        entered = threading.Event()
        release = threading.Event()
        second_error: list[ProviderError] = []

        def first_trial() -> str:
            entered.set()
            release.wait(timeout=2.0)
            return "ok"

        t1 = threading.Thread(target=lambda: breaker.call(first_trial))
        t1.start()
        self.assertTrue(entered.wait(timeout=2.0))

        try:
            breaker.call(lambda: "should-be-blocked")
        except ProviderError as exc:
            second_error.append(exc)
        finally:
            release.set()
            t1.join(timeout=2.0)

        self.assertEqual(len(second_error), 1)
        self.assertEqual(second_error[0].status, 503)
        self.assertEqual(breaker.state, "closed")

    def test_resilient_model_retries_and_trips_breaker(self) -> None:
        sleeps: list[float] = []
        clock = FakeClock()
        breaker = CircuitBreaker(failure_threshold=2, reset_seconds=30.0, clock=clock)
        inner = FlakyModel(
            [
                ProviderError("429", retryable=True, status=429),
                Completion(text="Answer [1]", input_tokens=5, output_tokens=3, model="flaky"),
                ProviderError("500", retryable=True, status=500),
                ProviderError("500", retryable=True, status=500),
                ProviderError("500", retryable=True, status=500),
                ProviderError("500", retryable=True, status=500),
            ]
        )
        model = ResilientModel(inner, breaker=breaker, sleep=sleeps.append)

        ok = model.complete("sys", "user")
        self.assertEqual(ok.text, "Answer [1]")
        self.assertEqual(len(sleeps), 1)

        with self.assertRaises(ProviderError):
            model.complete("sys", "user")
        with self.assertRaises(ProviderError):
            model.complete("sys", "user")
        self.assertEqual(breaker.state, "open")

    def test_gemini_model_counts_thinking_tokens(self) -> None:
        captured: dict[str, Any] = {}

        def fake_transport(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: float) -> dict[str, Any]:
            captured["url"] = url
            captured["payload"] = payload
            captured["headers"] = headers
            captured["timeout"] = timeout
            return {
                "candidates": [{"content": {"parts": [{"text": "24 days [1]"}]}}],
                "usageMetadata": {
                    "promptTokenCount": 42,
                    "candidatesTokenCount": 8,
                    "thoughtsTokenCount": 19,
                },
            }

        model = GeminiModel(api_key="test-key", model="gemini-3.5-flash-lite", transport=fake_transport)
        reply = model.complete("Follow sources.", "Annual leave?")
        self.assertEqual(reply.text, "24 days [1]")
        self.assertEqual(reply.input_tokens, 42)
        self.assertEqual(reply.output_tokens, 27)  # 8 candidate + 19 thinking tokens
        self.assertEqual(captured["headers"]["x-goog-api-key"], "test-key")

    def test_openai_model_and_http_error_classification(self) -> None:
        def ok_transport(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: float) -> dict[str, Any]:
            _ = (url, payload, headers, timeout)
            return {
                "choices": [{"message": {"content": "10 sick days [1]"}}],
                "usage": {"prompt_tokens": 30, "completion_tokens": 6},
            }

        model = OpenAIModel(
            api_key="groq-key",
            model="openai/gpt-oss-20b",
            api_url="https://api.groq.com/openai/v1/chat/completions",
            transport=ok_transport,
        )
        reply = model.complete("sys", "sick leave?")
        self.assertEqual(reply.text, "10 sick days [1]")
        self.assertEqual(reply.input_tokens, 30)
        self.assertEqual(reply.output_tokens, 6)

        def err_401(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: float) -> dict[str, Any]:
            _ = (url, payload, headers, timeout)
            raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, io.BytesIO(b""))

        with self.assertRaises(ProviderError) as bad_auth:
            OpenAIModel(api_key="bad", transport=lambda u, p, h, t: (_ for _ in ()).throw(
                ProviderError("HTTP 401", retryable=False, status=401)
            )).complete("s", "u")
        self.assertFalse(bad_auth.exception.retryable)

        # Verify _post_json directly classifies 401 as non-retryable and 429 as retryable.
        import app.providers as providers_mod
        orig_urlopen = providers_mod.urllib.request.urlopen
        try:
            def fake_urlopen_401(*args: Any, **kwargs: Any) -> Any:
                raise urllib.error.HTTPError("https://api.example/v1", 401, "Unauthorized", {}, io.BytesIO(b""))
            providers_mod.urllib.request.urlopen = fake_urlopen_401  # type: ignore[assignment]
            with self.assertRaises(ProviderError) as ctx_401:
                providers_mod._post_json("https://api.example/v1", {}, {})
            self.assertFalse(ctx_401.exception.retryable)

            def fake_urlopen_429(*args: Any, **kwargs: Any) -> Any:
                raise urllib.error.HTTPError("https://api.example/v1", 429, "Too Many Requests", {}, io.BytesIO(b""))
            providers_mod.urllib.request.urlopen = fake_urlopen_429  # type: ignore[assignment]
            with self.assertRaises(ProviderError) as ctx_429:
                providers_mod._post_json("https://api.example/v1", {}, {})
            self.assertTrue(ctx_429.exception.retryable)
        finally:
            providers_mod.urllib.request.urlopen = orig_urlopen

    def test_unreachable_endpoint_triggers_degraded_mode(self) -> None:
        settings = Settings(
            llm_provider="openai",
            llm_api_url="http://127.0.0.1:9/v1/chat/completions",
            llm_api_key="not-a-real-key",
        )
        model = build_chat_model(settings, sleep=lambda _: None)
        hits = [
            Hit(
                chunk=Chunk(
                    id=1,
                    tenant_id="acme",
                    document_id="leave-policy",
                    title="Leave Policy",
                    department="general",
                    section="Annual leave",
                    text="Every employee gets 24 days of paid annual leave in a calendar year.",
                    embedding=(1.0,),
                ),
                score=0.032,
                overlap=3,
                similarity=0.85,
            )
        ]

        try:
            model.complete("sys", "How many annual leave days?")
            self.fail("Expected ProviderError on unreachable port 9")
        except ProviderError:
            payload = degraded_response(hits)

        self.assertEqual(payload["status"], "degraded")
        self.assertIn("The AI service is not available. Closest passages:", payload["text"])
        self.assertIn("24 days of paid annual leave", payload["text"])
        self.assertEqual(payload["input_tokens"], 0)
        self.assertEqual(payload["output_tokens"], 0)

    def test_build_chat_model_selects_expected_provider(self) -> None:
        offline = build_chat_model(Settings(llm_provider="offline"))
        self.assertIsInstance(offline, ResilientModel)
        self.assertIsInstance(offline.inner, OfflineModel)

        gemini = build_chat_model(Settings(llm_provider="gemini", llm_api_key="g-key", llm_model="gemini-3.5-flash-lite"))
        self.assertIsInstance(gemini.inner, GeminiModel)

        openai = build_chat_model(Settings(llm_provider="openai", llm_api_key="o-key", llm_model="openai/gpt-oss-20b"))
        self.assertIsInstance(openai.inner, OpenAIModel)


if __name__ == "__main__":
    unittest.main(verbosity=2)

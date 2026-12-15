from __future__ import annotations

import random
import threading
import time
from collections.abc import Callable
from typing import TypeVar

from app.domain import ProviderError

T = TypeVar("T")


def retry(
    work: Callable[[], T],
    attempts: int = 3,
    base_delay: float = 0.5,
    sleep: Callable[[float], None] = time.sleep,
) -> T:
    """Try again only for temporary failures, waiting longer each time."""
    if attempts < 1:
        raise ValueError("attempts must be at least 1")
    for attempt in range(1, attempts + 1):
        try:
            return work()
        except ProviderError as error:
            if not error.retryable or attempt == attempts:
                raise
            # Random jitter stops many clients retrying at the same instant.
            sleep(base_delay * (2 ** (attempt - 1)) * random.uniform(0.5, 1.5))
    raise ValueError("attempts must be at least 1")


class CircuitBreaker:
    """Thread-safe three-state circuit breaker (closed, open, half-open)."""

    def __init__(
        self,
        failure_threshold: int = 3,
        reset_seconds: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if failure_threshold < 1:
            raise ValueError("failure_threshold must be at least 1")
        self._failure_threshold = failure_threshold
        self._reset_seconds = reset_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._state = "closed"
        self._failures = 0
        self._opened_at = 0.0
        self._half_open_in_flight = False

    def _refresh_state_locked(self) -> str:
        if self._state == "open" and (self._clock() - self._opened_at) >= self._reset_seconds:
            self._state = "half-open"
            self._half_open_in_flight = False
        return self._state

    @property
    def state(self) -> str:
        with self._lock:
            return self._refresh_state_locked()

    def call(self, work: Callable[[], T]) -> T:
        is_trial = False
        with self._lock:
            current = self._refresh_state_locked()
            if current == "open":
                raise ProviderError(
                    "Model provider circuit breaker is open.",
                    retryable=False,
                    status=503,
                )
            if current == "half-open":
                if self._half_open_in_flight:
                    raise ProviderError(
                        "Model provider circuit breaker trial already in progress.",
                        retryable=False,
                        status=503,
                    )
                self._half_open_in_flight = True
                is_trial = True

        try:
            result = work()
        except ProviderError:
            with self._lock:
                self._failures += 1
                self._half_open_in_flight = False
                if is_trial or self._failures >= self._failure_threshold:
                    self._state = "open"
                    self._opened_at = self._clock()
            raise
        except BaseException:
            if is_trial:
                with self._lock:
                    self._half_open_in_flight = False
            raise

        with self._lock:
            self._failures = 0
            self._state = "closed"
            self._half_open_in_flight = False
        return result

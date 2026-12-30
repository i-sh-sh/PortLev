"""Keep the assistant answering when the AI provider is slow or down (AB#214).

`ask_ai` returns the AI answer, or None when the caller should use its own local answer.
"""
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import logging
import os
import threading
import time

from app import ai_client
from app.ai_monitoring import monitor

log = logging.getLogger("uvicorn.error")

DEFAULT_TIMEOUT_SECONDS = 3.0
MAX_CONCURRENT_CALLS = 16
FAILURES_BEFORE_PAUSE = 3
PAUSE_SECONDS = 30.0

_slots = threading.BoundedSemaphore(MAX_CONCURRENT_CALLS)
_pool = ThreadPoolExecutor(MAX_CONCURRENT_CALLS, thread_name_prefix="ai")


class CircuitBreaker:
    """After several failures in a row, skip the AI for a while, then let one request test it."""

    def __init__(self):
        self._clock = time.monotonic
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self._failures = 0
            self._retry_at = 0.0

    def allows_call(self) -> bool:
        with self._lock:
            if self._failures < FAILURES_BEFORE_PAUSE:
                return True
            if self._clock() < self._retry_at:
                return False
            # The pause is over: this request tests the AI, the others keep waiting.
            self._retry_at = self._clock() + PAUSE_SECONDS
            return True

    def record_failure(self) -> None:
        with self._lock:
            self._failures += 1
            self._retry_at = self._clock() + PAUSE_SECONDS


breaker = CircuitBreaker()


def timeout_seconds() -> float:
    try:
        value = float(os.getenv("ASSISTANT_LLM_TIMEOUT_SECONDS", ""))
    except ValueError:
        return DEFAULT_TIMEOUT_SECONDS
    return value if 0 < value < float("inf") else DEFAULT_TIMEOUT_SECONDS


def ask_ai(
    generate_fn: Callable[..., ai_client.AIResponse],
    *args,
    timeout: float | None = None,
    **kwargs,
) -> ai_client.AIResponse | None:
    """Call the AI once, for a limited time. None means: use the local answer."""
    if not _slots.acquire(blocking=False):
        monitor.record_ai_call("busy")
        return None  # too many AI calls right now
    if not breaker.allows_call():
        _slots.release()
        monitor.record_ai_call("paused")
        return None

    # The call runs in its own thread, so the limit covers all of it, including a reply
    # that arrives slowly. A reply that comes after the limit is ignored.
    limit = timeout or timeout_seconds()
    try:
        settings = ai_client.load_ai_settings()
        settings = replace(settings, timeout=min(settings.timeout, limit))
        call = _pool.submit(generate_fn, *args, settings=settings, **kwargs)
    except Exception as exc:
        _slots.release()
        monitor.record_ai_call("error")
        log.warning("AI call was not sent: %s", type(exc).__name__)
        return None
    # A slow call keeps its slot until it really ends.
    call.add_done_callback(lambda _: _slots.release())

    try:
        reply = call.result(timeout=limit)
    except Exception as exc:
        # Only an outage counts; any other error means the AI did reply.
        if isinstance(exc, TimeoutError) or getattr(exc, "retryable", False):
            breaker.record_failure()
        else:
            breaker.reset()
        timed_out = isinstance(exc, TimeoutError) or getattr(exc, "status_code", None) == 504
        monitor.record_ai_call("timeout" if timed_out else "error")
        # Never log the question or the reply, only the kind of failure.
        log.warning("AI call failed, using the local answer: %s %s",
                    type(exc).__name__, getattr(exc, "status_code", ""))
        return None
    breaker.reset()
    monitor.record_ai_call("answered")
    return reply

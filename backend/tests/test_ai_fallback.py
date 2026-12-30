"""The assistant keeps answering when the AI is slow or down (AB#214)."""
import http.client
import io
import logging
import threading
import time
import urllib.error

import pytest

from app import ai_client, ai_fallback
from app.assistant_context import AssistantRecommendRequest, build_assignment_context
from app.assistant_ranking import chat_with_assistant, clear_recommendation_cache, recommend_assignments

REPLY = ai_client.AIResponse(text="תשובה מה-AI", data={"summary": "סיכום מה-AI", "reasons": []})


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("AI_API_KEY", "secret-key")
    monkeypatch.delenv("AI_TIMEOUT_SECONDS", raising=False)
    monkeypatch.delenv("ASSISTANT_LLM_TIMEOUT_SECONDS", raising=False)
    ai_fallback.breaker.reset()
    clear_recommendation_cache()
    yield
    ai_fallback.breaker.reset()
    clear_recommendation_cache()


@pytest.fixture
def clock(monkeypatch):
    """A clock the test moves by hand."""
    now = [1000.0]
    monkeypatch.setattr(ai_fallback.breaker, "_clock", lambda: now[0])
    return now


def context(question="במה כדאי להתמקד?"):
    return build_assignment_context(user_uid="alice", request=AssistantRecommendRequest(
        question=question, assignments=[{"id": 1, "name": "תרגיל 1", "status": "new"}]))


def works(*args, **kwargs):
    return REPLY


def down(*args, **kwargs):
    raise ai_client.AIClientError(502, "תקלה", retryable=True)


@pytest.mark.parametrize("problem", [
    urllib.error.URLError("disconnected"),
    ConnectionResetError(),
    http.client.IncompleteRead(b""),
    TimeoutError(),
    *(urllib.error.HTTPError("https://ai", code, "", {}, io.BytesIO()) for code in (429, 500, 503)),
])
def test_provider_problems_give_the_local_answer(monkeypatch, problem):
    class BrokenOpener:
        def open(self, *args, **kwargs):
            raise problem

    monkeypatch.setattr(ai_client.urllib.request, "build_opener", lambda *args: BrokenOpener())
    ranked = recommend_assignments(context())
    assert ranked.source == "fallback"
    assert [item.id for item in ranked.recommendations] == [1]
    assert chat_with_assistant(context("שלום")).source == "fallback"
    assert ai_fallback.breaker._failures == 2


def test_slow_reply_is_cut_off_and_ignored():
    finish, finished = threading.Event(), threading.Event()
    calls = []

    def slow(*args, **kwargs):
        calls.append(kwargs["settings"].timeout)
        finish.wait(5)
        finished.set()
        return REPLY

    started = time.monotonic()
    result = recommend_assignments(context(), generate_fn=slow, llm_timeout=0.1)
    assert time.monotonic() - started < 1
    assert result.source == "fallback"
    assert ai_fallback.breaker._failures == 1

    finish.set()
    assert finished.wait(5)
    assert result.source == "fallback"
    assert calls == [0.1]  # sent once, never again


@pytest.mark.parametrize("value, expected", [
    (None, 3), ("5", 5), ("0", 3), ("-1", 3), ("abc", 3), ("nan", 3), ("inf", 3),
])
def test_time_limit_is_three_seconds_unless_configured(monkeypatch, value, expected):
    if value is not None:
        monkeypatch.setenv("ASSISTANT_LLM_TIMEOUT_SECONDS", value)
    used = []
    ai_fallback.ask_ai(lambda settings: used.append(settings.timeout))
    assert used == [expected]


def test_repeated_failures_pause_the_ai_and_it_comes_back(clock):
    for _ in range(ai_fallback.FAILURES_BEFORE_PAUSE):
        assert ai_fallback.ask_ai(down) is None
    for _ in range(ai_fallback.MAX_CONCURRENT_CALLS + 1):  # skipped calls do not use up the slots
        assert recommend_assignments(context(), generate_fn=works).source == "fallback"
    assert ai_fallback.breaker._failures == ai_fallback.FAILURES_BEFORE_PAUSE

    # Still down after the pause: one test call, then another pause.
    clock[0] += ai_fallback.PAUSE_SECONDS
    assert ai_fallback.ask_ai(down) is None
    assert not ai_fallback.breaker.allows_call()

    # Working again: the same question gets an AI answer, not the earlier backup one.
    clock[0] += ai_fallback.PAUSE_SECONDS
    assert recommend_assignments(context(), generate_fn=works).source == "ai"
    assert chat_with_assistant(context("שלום"), generate_fn=works).source == "ai"


def test_only_one_request_tests_the_ai_after_a_pause(clock):
    for _ in range(ai_fallback.FAILURES_BEFORE_PAUSE):
        ai_fallback.breaker.record_failure()
    clock[0] += ai_fallback.PAUSE_SECONDS
    assert [ai_fallback.breaker.allows_call() for _ in range(3)] == [True, False, False]


def test_an_error_that_is_not_an_outage_ends_the_pause(clock):
    def rejected(*args, **kwargs):
        raise ai_client.AIClientError(400, "בקשה לא תקינה")

    for _ in range(ai_fallback.FAILURES_BEFORE_PAUSE):
        ai_fallback.ask_ai(down)
    clock[0] += ai_fallback.PAUSE_SECONDS
    for _ in range(ai_fallback.FAILURES_BEFORE_PAUSE):
        assert ai_fallback.ask_ai(rejected) is None
    assert ai_fallback.ask_ai(works) is REPLY


def test_a_reply_that_trickles_in_is_stopped(monkeypatch):
    class Trickle(io.BytesIO):
        def read1(self, size):
            time.sleep(0.02)
            return super().read1(1)

    monkeypatch.setattr(ai_client.urllib.request, "build_opener",
                        lambda *args: type("Opener", (), {"open": lambda *a, **k: Trickle(b"." * 20)})())
    with pytest.raises(ai_client.AIClientError) as error:
        ai_client._send_request(None, timeout=0.1)
    assert error.value.status_code == 504


def test_invalid_settings_do_not_use_up_the_slots(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "unknown")
    for _ in range(ai_fallback.MAX_CONCURRENT_CALLS + 1):
        assert ai_fallback.ask_ai(works) is None
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    assert ai_fallback.ask_ai(works) is REPLY


def test_a_slow_call_keeps_its_slot_until_it_ends(monkeypatch):
    monkeypatch.setattr(ai_fallback, "_slots", threading.BoundedSemaphore(1))
    finish = threading.Event()
    assert ai_fallback.ask_ai(lambda settings: finish.wait(5), timeout=0.05) is None
    assert ai_fallback.ask_ai(works) is None
    assert ai_fallback.breaker._failures == 1  # being busy is not a failure
    finish.set()
    assert ai_fallback._slots.acquire(timeout=5)
    assert ai_fallback.breaker._failures == 1  # a late reply does not cancel the failure


def test_log_has_no_question_or_key(caplog):
    def leaky(prompt, settings):
        raise ValueError(f"{prompt} {settings.api_key}")

    with caplog.at_level(logging.WARNING, logger="uvicorn.error"):
        ai_fallback.ask_ai(leaky, "שאלה פרטית")
    assert "ValueError" in caplog.text
    assert "שאלה פרטית" not in caplog.text and "secret-key" not in caplog.text

"""Counting the assistant's answers, the alert, and keeping the other screens fast (AB#215)."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import logging
import threading
import time

from fastapi.testclient import TestClient
import pytest

from app import ai_client, ai_fallback, ai_monitoring
from app.ai_monitoring import ALERT_EVERY, KEPT_TIMES, Monitor, monitor
from app.assistant_ranking import clear_recommendation_cache
from app.firebase import User, get_current_user
from app.main import app
from app.schedule_service import ScheduleResult
from scripts import check_assistant
from tests.test_schedule_store import FakeFirestore

CHAT = {"question": "שלום"}
RANKING = {"question": "במה להתמקד?", "assignments": [{"id": 1, "name": "תרגיל סודי", "status": "new"}]}
GEMINI_REPLY = json.dumps({"candidates": [{"content": {"parts": [{"text": '{"summary": "תשובה"}'}]}}]}).encode()


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    def clean():
        ai_fallback.breaker.reset()
        monitor.reset()
        clear_recommendation_cache()

    monkeypatch.setattr("app.routers.assistant.get_db", FakeFirestore)
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("AI_API_KEY", "secret-key")
    monkeypatch.delenv("ASSISTANT_LLM_TIMEOUT_SECONDS", raising=False)
    monkeypatch.setitem(app.dependency_overrides, get_current_user,
                        lambda: User("private-uid", "private@mail", "private-name"))
    clean()
    yield
    clean()


@pytest.fixture
def provider(monkeypatch):
    """Replace the network call to the AI. The test chooses what it does."""
    def use(reply):
        monkeypatch.setattr(ai_client, "_send_request", reply)
    use(lambda *args, **kwargs: GEMINI_REPLY)
    return use


@pytest.fixture
def server(provider):
    """A client that runs on the server itself, and keeps one thread pool like the real server."""
    with TestClient(app, client=("127.0.0.1", 1)) as client:
        yield client


def ask(client, body):
    response = client.post("/api/assistant/recommend", json=body)
    assert response.status_code == 200
    return response.json()


def broken(*args, **kwargs):
    raise ai_client.AIClientError(502, "תקלה", retryable=True)


def alerts(caplog):
    return [record.getMessage() for record in caplog.records if "ALERT" in record.getMessage()]


def test_working_ai_is_counted_without_an_alert(server, provider, caplog):
    provider(lambda *args, **kwargs: time.sleep(0.05) or GEMINI_REPLY)
    assert ask(server, CHAT)["source"] == ask(server, RANKING)["source"] == "ai"
    numbers = server.get("/api/monitoring").json()
    assert (numbers["answers"], numbers["unavailable"], numbers["availability_percent"]) == (2, 0, 100.0)
    assert numbers["answer_seconds_p95"] >= 0.05
    assert numbers["ai_calls"] == {"answered": 2} and numbers["backup_answers"] == 0
    assert alerts(caplog) == []


def test_provider_fault_raises_one_alert_and_shows_in_the_numbers(server, provider, caplog):
    provider(broken)
    for _ in range(5):
        assert ask(server, CHAT)["source"] == "fallback"
    assert len(alerts(caplog)) == 1
    numbers = server.get("/api/monitoring").json()
    assert (numbers["unavailable"], numbers["availability_percent"]) == (5, 0.0)
    assert numbers["ai_calls"] == {"error": 3, "paused": 2} and numbers["backup_answers"] == 5


def test_a_backup_ranking_counts_as_available(server, provider, caplog):
    provider(broken)
    assert ask(server, RANKING)["source"] == "fallback"
    numbers = server.get("/api/monitoring").json()
    assert (numbers["answers"], numbers["unavailable"], numbers["backup_answers"]) == (1, 0, 1)
    assert alerts(caplog) == []


def test_a_study_answer_is_not_a_backup(server, monkeypatch):
    monkeypatch.setattr("app.routers.assistant.get_user_schedule",
                        lambda uid, start, end: ScheduleResult(start, end, "v1", []))
    assert ask(server, {"question": "מתי כדאי לי ללמוד בשבוע הבא?"})["source"] == "fallback"
    numbers = monitor.summary()
    assert (numbers["answers"], numbers["unavailable"], numbers["backup_answers"]) == (1, 0, 0)


def test_a_server_error_counts_as_unavailable(server, monkeypatch):
    def no_database(*args):
        raise RuntimeError("no database")

    monkeypatch.setattr("app.routers.assistant.get_user_schedule", no_database)
    response = server.post("/api/assistant/recommend", json={"question": "אילו שיעורים יש לי היום?"})
    assert response.status_code == 503
    assert monitor.summary()["unavailable"] == 1


@pytest.mark.parametrize("problem", [TimeoutError(), ai_client.AIClientError(504, "איטי", retryable=True)])
def test_slow_and_busy_ai_are_counted_separately(monkeypatch, problem):
    def slow(settings):
        raise problem

    ai_fallback.ask_ai(slow)
    monkeypatch.setattr(ai_fallback, "_slots", threading.BoundedSemaphore(1))
    ai_fallback._slots.acquire()
    ai_fallback.ask_ai(slow)
    assert monitor.summary()["ai_calls"] == {"timeout": 1, "busy": 1}


@pytest.fixture
def now(monkeypatch):
    """A clock the test can move."""
    time_now = [datetime(2026, 12, 31, 20, tzinfo=timezone.utc)]
    monkeypatch.setattr(ai_monitoring, "utc_now", lambda: time_now[0])
    return time_now


def test_alert_only_below_the_target_and_once_an_hour(now, caplog):
    numbers = Monitor()
    for _ in range(999):
        numbers.record_answer(True, False, 0.1)
    numbers.record_answer(False, True, 0.1)
    assert numbers.summary()["availability_percent"] == 99.9
    assert alerts(caplog) == []  # exactly on the target

    numbers.record_answer(False, True, 0.1)
    numbers.record_answer(False, True, 0.1)
    assert len(alerts(caplog)) == 1 and "99.800%" in alerts(caplog)[0]
    now[0] += ALERT_EVERY
    numbers.record_answer(False, True, 0.1)
    assert len(alerts(caplog)) == 2


def test_a_new_month_starts_from_zero(now):
    numbers = Monitor()
    numbers.record_answer(False, True, 0.1)
    now[0] += timedelta(days=1)
    numbers.record_answer(True, False, 0.1)
    assert numbers.summary()["availability_percent"] == 100.0
    now[0] += timedelta(days=365)  # the same month, a year later
    assert numbers.summary()["availability_percent"] is None


def test_p95_uses_the_latest_answers():
    numbers = Monitor()
    for _ in range(KEPT_TIMES):
        numbers.record_answer(True, False, 9999)
    for seconds in range(KEPT_TIMES, 0, -1):
        numbers.record_answer(True, False, seconds)
    assert numbers.summary()["answer_seconds_p95"] == 951


def test_nothing_personal_in_the_numbers_or_the_log(server, provider, caplog):
    caplog.set_level(logging.DEBUG)
    provider(broken)
    ask(server, {**RANKING, "question": "שאלה פרטית"})
    ask(server, RANKING)
    everything = caplog.text + server.get("/api/monitoring").text
    assert "ALERT" in everything
    for private in ("שאלה פרטית", "תרגיל סודי", "private", "secret-key"):
        assert private not in everything


@pytest.mark.parametrize("method, path", [("GET", "/api/monitoring"), ("POST", "/api/monitoring/check")])
def test_only_the_server_itself_may_read_the_numbers(provider, method, path):
    outside = TestClient(app, client=("172.18.0.1", 1))
    assert outside.request(method, path, headers={"X-Forwarded-For": "127.0.0.1"}).status_code == 403
    assert monitor.summary()["answers"] == 0


def test_availability_check_reports_a_fault(server, provider, monkeypatch, capsys):
    monkeypatch.delitem(app.dependency_overrides, get_current_user)  # the script has no login
    monkeypatch.setattr(check_assistant, "call", lambda url, method: server.request(method, url).json())
    check_assistant.main("/api/monitoring")
    printed = capsys.readouterr().out
    assert "OK: the assistant answers" in printed and "no questions yet" in printed
    assert monitor.summary()["answers"] == 0  # the check is not a student

    provider(broken)
    monitor.record_answer(False, True, 0.1)
    with pytest.raises(SystemExit, match="the AI did not answer"):
        check_assistant.main("/api/monitoring")
    assert "0.0% (target 99.9%): BELOW TARGET" in capsys.readouterr().out


def test_availability_check_reports_a_server_that_is_down():
    with pytest.raises(SystemExit, match="the server did not answer"):
        check_assistant.main("http://127.0.0.1:1")


def test_a_reply_that_cannot_be_used_counts_as_a_backup(server, provider):
    provider(lambda *args, **kwargs: GEMINI_REPLY.replace(b"summary", b"other"))
    assert ask(server, RANKING)["source"] == "fallback"
    assert monitor.summary()["backup_answers"] == 1


def test_other_screens_answer_while_the_ai_is_stuck(server, provider):
    """The server has 40 threads for all the screens. 60 waiting questions must not take them all."""
    finish = threading.Event()

    def stuck(*args, **kwargs):
        finish.wait(10)
        return GEMINI_REPLY

    provider(stuck)
    with ThreadPoolExecutor(60) as pool:
        questions = [pool.submit(ask, server, CHAT) for _ in range(60)]
        deadline = time.monotonic() + 2
        while monitor.summary()["answers"] < 60 - ai_fallback.MAX_CONCURRENT_CALLS and time.monotonic() < deadline:
            time.sleep(0.01)
        started = time.monotonic()
        assert server.get("/api/health").status_code == 200
        waited = time.monotonic() - started
        finish.set()
        answers = [question.result()["source"] for question in questions]
    assert waited < 0.5
    assert answers.count("ai") == ai_fallback.MAX_CONCURRENT_CALLS

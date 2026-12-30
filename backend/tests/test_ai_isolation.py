"""One student's data never reaches another student, the AI, or the log by mistake (AB#213, AB#216).

The tests go through the real route. Only the last step, sending to Gemini, is replaced,
so `sent` holds exactly what would have left the server.
"""
from concurrent.futures import ThreadPoolExecutor
import io
import json
import logging
import threading
import time
import urllib.error

from fastapi import HTTPException
from fastapi.testclient import TestClient
from firebase_admin import auth
import pytest

from app import ai_client, ai_fallback, firebase
from app.ai_monitoring import monitor
from app.assistant_ranking import clear_recommendation_cache
from app.main import app
from app.routers import assistant
from app.schedule_service import ScheduleResult
from tests.test_schedule_store import FakeFirestore

RANKING, CHAT = "במה כדאי להתמקד השבוע?", "ספר לי על הקורסים שלי"
SCHEDULE, STUDY = "אילו שיעורים יש לי היום?", "מתי כדאי לי ללמוד היום?"
MOODLE_TOKEN = "0123456789abcdef0123456789ABCDEF"
AI_KEY = "secret-gemini-key"
# Every place where Alice could write Bob's ID.
BOBS_ID = {"uid": "uid-bob", "userId": "uid-bob", "email": "bob@jct.ac.il"}
client = TestClient(app)


@pytest.fixture(autouse=True)
def two_students(monkeypatch):
    def verify(token):
        if token not in ("alice", "bob"):
            raise HTTPException(401)
        return firebase.User(uid=f"uid-{token}", email=f"{token}@jct.ac.il", name=f"{token} Levi")

    # Alice imported course 7 from Moodle, and Bob imported course 9.
    db = FakeFirestore()
    db.records[("users", "uid-alice")] = {"moodleSelectedCourses": [{"id": 7, "fullname": "alice-course"}]}
    db.records[("users", "uid-bob")] = {"moodleSelectedCourses": [{"id": 9, "fullname": "bob-course"}]}
    monkeypatch.setattr(assistant, "get_db", lambda: db)
    monkeypatch.setattr(firebase, "verify_id_token", verify)
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("AI_API_KEY", AI_KEY)
    ai_fallback.breaker.reset()
    clear_recommendation_cache()
    yield db
    ai_fallback.breaker.reset()
    clear_recommendation_cache()


@pytest.fixture
def sent(monkeypatch):
    """Every prompt that would have gone to Gemini. Reply number N is "reply N"."""
    prompts = []

    def fake_send(request, *, timeout):
        assert AI_KEY not in request.full_url  # the key travels in the header only
        prompts.append(request.data.decode())
        text = json.dumps({"summary": f"reply {len(prompts)}", "reasons": []})
        return json.dumps({"candidates": [{"content": {"parts": [{"text": text}]}}]}).encode()

    monkeypatch.setattr(ai_client, "_send_request", fake_send)
    return prompts


def body(owner, question, **extra):
    course = {"alice": 7, "bob": 9}[owner]
    return {
        "question": question,
        "courses": [{"id": course, "fullname": f"{owner}-course"}],
        "assignments": [{"id": 1, "name": f"{owner}-assignment", "courseId": course}],
        "history": [{"role": "user", "text": f"{owner}-history"}],
        **extra,
    }


def ask(login, payload, **options):
    return client.post("/api/assistant/recommend", json=payload,
                       headers={"Authorization": f"Bearer {login}", **options.pop("headers", {})}, **options)


def ask_as_bob(login, payload):
    """Send Bob's ID in the body, the address and a header."""
    return ask(login, {**payload, **BOBS_ID}, params=BOBS_ID, headers={"X-User-Id": "uid-bob"})


@pytest.mark.parametrize("question", [RANKING, CHAT])
def test_each_prompt_and_answer_hold_only_the_callers_data(sent, question):
    for own, other in (("alice", "bob"), ("bob", "alice")):
        answer = ask_as_bob(own, body(own, question))
        assert answer.json()["source"] == "ai"
        assert f"{own}-assignment" in sent[-1] and f"{own}-course" in sent[-1]
        assert other not in sent[-1] + answer.text
        # The AI does not need to know who is asking.
        assert not any(detail in sent[-1] for detail in ("uid-", "@jct.ac.il", "Levi"))


@pytest.mark.parametrize("question", [SCHEDULE, STUDY])
def test_the_schedule_is_read_for_the_logged_in_user(monkeypatch, question):
    asked_for = []

    def read_schedule(uid, start, end):
        asked_for.append(uid)
        return ScheduleResult(start, end, "v1", [])

    monkeypatch.setattr(assistant, "get_user_schedule", read_schedule)
    assert ask_as_bob("alice", body("alice", question)).status_code == 200
    assert asked_for == ["uid-alice"]


@pytest.mark.parametrize("question", [RANKING, CHAT, STUDY])
def test_an_assignment_from_another_students_course_is_dropped(monkeypatch, sent, question):
    monkeypatch.setattr(assistant, "get_user_schedule", lambda uid, start, end: ScheduleResult(start, end, "v1", []))
    mixed = body("alice", question)
    mixed["courses"] += body("bob", question)["courses"]
    mixed["assignments"] += [{"id": 2, "name": "bob-assignment", "courseId": 9}, {"id": 3, "name": "bob-no-course"}]
    answer = ask("alice", mixed)
    assert answer.status_code == 200 and answer.json()["total_open"] == 1
    assert "bob" not in answer.text + "".join(sent)


def test_without_a_saved_course_list_the_assignments_are_kept(two_students, sent):
    two_students.records[("users", "uid-alice")] = {}  # Moodle was disconnected
    assert ask("alice", body("alice", RANKING)).json()["total_open"] == 1


def test_a_failed_course_check_is_reported(monkeypatch, sent):
    monkeypatch.setattr(assistant, "get_db", lambda: 1 / 0)
    assert ask("alice", body("alice", RANKING)).status_code == 503
    assert sent == []


def test_identical_requests_of_two_users_do_not_share_the_cache(two_students, sent):
    two_students.records[("users", "uid-alice")] = two_students.records[("users", "uid-bob")]  # the same course
    replies = [ask_as_bob(name, body("bob", RANKING)).json()["summary"] for name in ("bob", "alice", "bob", "alice")]
    # The repeated questions come from the cache, each from its own user's entry.
    assert replies == ["reply 1", "reply 2", "reply 1", "reply 2"]


def test_a_refused_login_never_reaches_the_ai(sent):
    assert ask("mallory", body("alice", CHAT)).status_code == 401
    assert client.post("/api/assistant/recommend", json=body("alice", CHAT)).status_code == 401
    assert sent == []


@pytest.mark.parametrize("question", [RANKING, CHAT])
@pytest.mark.parametrize("secret", [MOODLE_TOKEN, "moodlemobile://token=c2l0ZTo6OnRva2Vu"])
def test_tokens_are_removed_before_the_prompt(sent, caplog, question, secret):
    history = [{"role": "user", "text": f"wstoken={secret}"}]
    with caplog.at_level(logging.DEBUG):
        answer = ask("alice", body("alice", f"{question} הטוקן שלי{secret} תודה", history=history, moodleToken=secret))
    assert "תודה" in sent[0]
    assert secret not in sent[0] + answer.text
    assert "תודה" not in caplog.text  # the question is not logged


def test_long_numbers_in_a_question_are_kept(sent):
    numbers = "0b10110011100011110000111100001111 170141183460469231731687303715884105727"
    ask("alice", body("alice", f"{CHAT} {numbers}"))
    assert numbers in sent[0]


@pytest.mark.parametrize("question", [RANKING, CHAT])
def test_provider_errors_leak_nothing_to_the_answer_or_the_log(monkeypatch, caplog, question):
    class BrokenOpener:
        def open(self, request, timeout):
            secrets = f"{request.headers} {request.data.decode()}"
            raise urllib.error.HTTPError(secrets, 500, secrets, {}, io.BytesIO(secrets.encode()))

    monkeypatch.setattr(ai_client.urllib.request, "build_opener", lambda *args: BrokenOpener())
    with caplog.at_level(logging.DEBUG):
        answer = ask("alice", body("alice", question))
    assert answer.json()["source"] == "fallback"
    assert "AI call failed" in caplog.text
    assert AI_KEY not in answer.text + caplog.text
    assert "alice-assignment" not in caplog.text


@pytest.mark.parametrize("payload", [
    {"moodleToken": MOODLE_TOKEN},  # no question
    {"question": MOODLE_TOKEN * 20},  # too long
])
def test_an_invalid_request_is_not_repeated_in_the_answer(payload):
    answer = ask("alice", payload)
    assert answer.status_code == 422
    assert MOODLE_TOKEN not in answer.text


def test_an_invalid_registration_does_not_repeat_the_password():
    answer = client.post("/api/auth/register", json={"password": ["my-password"]})
    assert answer.status_code == 422
    assert "my-password" not in answer.text


def test_a_refused_login_token_is_not_logged(monkeypatch, caplog):
    def refuse(token, **options):
        raise auth.InvalidIdTokenError(f"Wrong number of segments in token: {token.encode()}")  # Google's real message

    monkeypatch.undo()  # use the real login check
    monkeypatch.setattr(firebase, "get_app", lambda: None)
    monkeypatch.setattr(auth, "verify_id_token", refuse)
    with caplog.at_level(logging.DEBUG):
        assert ask("secret-login", {"question": CHAT}).status_code == 401
    assert "Wrong number of segments" in caplog.text
    assert "secret-login" not in caplog.text


# AB#216: the same isolation while the AI is failing.

def test_two_students_through_an_outage_and_the_recovery(monkeypatch, sent):
    def down(*args, **kwargs):
        raise ai_client.AIClientError(502, "down", retryable=True)

    working_ai, now = ai_client._send_request, [1000.0]
    monkeypatch.setattr(ai_fallback.breaker, "_clock", lambda: now[0])
    monitor.reset()

    monkeypatch.setattr(ai_client, "_send_request", down)
    both = body("alice", RANKING)["assignments"] + body("bob", RANKING)["assignments"]
    for own, other in (("alice", "bob"), ("bob", "alice")) * 2:
        answer = ask(own, body(own, RANKING, assignments=both))
        assert answer.json()["source"] == "fallback"
        assert f"{own}-assignment" in answer.text and other not in answer.text

    monkeypatch.setattr(ai_client, "_send_request", working_ai)
    assert ask("alice", body("alice", RANKING)).json()["source"] == "fallback"  # the pause is not over yet
    now[0] += 30
    # The same questions now get AI answers, so no backup answer was cached.
    assert [ask(name, body(name, RANKING)).json()["summary"] for name in ("alice", "bob")] == ["reply 1", "reply 2"]

    numbers = monitor.summary()
    # Three failures start the pause, so the next two questions never reach the AI.
    assert numbers["ai_calls"] == {"error": 3, "paused": 2, "answered": 2}
    assert (numbers["answers"], numbers["backup_answers"], numbers["unavailable"]) == (7, 5, 0)


def test_after_three_seconds_the_answer_is_local_and_a_late_reply_reaches_nobody(monkeypatch):
    monkeypatch.delenv("ASSISTANT_LLM_TIMEOUT_SECONDS", raising=False)
    monitor.reset()
    prompts = []
    is_stuck, release, late_reply_sent = threading.Event(), threading.Event(), threading.Event()

    def alice_is_stuck_until_release(request, *, timeout):
        prompts.append(request.data.decode())
        text = "quick reply"
        if "alice-history" in prompts[-1] and not release.is_set():
            is_stuck.set()
            release.wait(10)
            text = "late reply"
            late_reply_sent.set()
        return json.dumps({"candidates": [{"content": {"parts": [{"text": text}]}}]}).encode()

    monkeypatch.setattr(ai_client, "_send_request", alice_is_stuck_until_release)
    with ThreadPoolExecutor(1) as pool:
        started = time.monotonic()
        stuck = pool.submit(ask, "alice", body("alice", CHAT))
        assert is_stuck.wait(2)
        assert ask("bob", body("bob", CHAT)).json()["summary"] == "quick reply"
        assert time.monotonic() - started < 2  # Bob did not wait for Alice
        answer = stuck.result()
        assert answer.json()["source"] == "fallback" and "quick reply" not in answer.text
        assert 3 <= time.monotonic() - started < 4

    release.set()
    assert late_reply_sent.wait(5)
    for own, other in (("bob", "alice"), ("alice", "bob")):
        assert ask(own, body(own, CHAT)).json()["summary"] == "quick reply"
        assert other not in prompts[-1]
    assert monitor.summary()["ai_calls"] == {"timeout": 1, "answered": 3}

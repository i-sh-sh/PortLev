"""One student's data never reaches another student, the AI, or the log by mistake (AB#213).

The tests go through the real route. Only the last step, sending to Gemini, is replaced,
so `sent` holds exactly what would have left the server.
"""
from datetime import date, datetime
import io
import json
import logging
import urllib.error

import firebase_admin
from firebase_admin import credentials
from fastapi import HTTPException
from google.auth.credentials import AnonymousCredentials
import pytest

from app import ai_client, ai_fallback, assistant_schedule, assistant_study, firebase, schedule_service
from app.assistant_ranking import clear_recommendation_cache
from app.schedule_models import LessonDefinition
from app.schedule_store import ScheduleStore
from tests.test_schedule_routes import client, db  # noqa: F401 (db is a fixture)

RANKING, CHAT = "במה כדאי להתמקד השבוע?", "ספר לי על הקורסים שלי"
SCHEDULE, STUDY = "אילו שיעורים יש לי היום?", "מתי כדאי לי ללמוד היום?"
MOODLE_TOKEN = "0123456789abcdef0123456789ABCDEF"
AI_KEY = "secret-gemini-key"


@pytest.fixture(autouse=True)
def two_students(db, monkeypatch):  # noqa: F811
    """Alice and Bob, each with one lesson today, at different hours."""
    def verify(token):
        if token not in ("alice", "bob"):
            raise HTTPException(401, "Login required")
        return firebase.User(uid=f"uid-{token}", email=f"{token}@jct.ac.il", name=f"{token} Levi")

    today = date(2026, 12, 29)
    monkeypatch.setattr(firebase, "verify_id_token", verify)
    monkeypatch.setattr(schedule_service, "get_db", lambda: db)
    monkeypatch.setattr(assistant_schedule, "israel_today", lambda now=None: today)
    monkeypatch.setattr(assistant_study, "_israel_now", lambda now=None: datetime(2026, 12, 29, 8, 0))
    for name, start, end in (("alice", "09:00", "11:00"), ("bob", "15:00", "17:00")):
        ScheduleStore(db, f"uid-{name}").create_lesson(LessonDefinition(
            course_id=1, course_name=f"{name}-lesson", first_date=str(today), until_date=str(today),
            start_time=start, end_time=end, lesson_type="lecture", recurrence="once"))
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("AI_API_KEY", AI_KEY)
    ai_fallback.breaker.reset()
    clear_recommendation_cache()
    yield
    ai_fallback.breaker.reset()
    clear_recommendation_cache()


@pytest.fixture
def sent(monkeypatch):
    """Every request that would have gone to Gemini. Reply number N is "reply N"."""
    requests = []

    def fake_send(request, *, timeout):
        requests.append(request)
        text = json.dumps({"summary": f"reply {len(requests)}", "reasons": []})
        return json.dumps({"candidates": [{"content": {"parts": [{"text": text}]}}]}).encode()

    monkeypatch.setattr(ai_client, "_send_request", fake_send)
    return requests


def body(owner, question, /, **extra):
    """Both students use the same course and assignment IDs, with different names."""
    return {
        "question": question,
        "courses": [{"id": 7, "fullname": f"{owner}-course"}],
        "assignments": [{"id": 1, "name": f"{owner}-assignment", "courseId": 7, "status": "new"}],
        "history": [{"role": "user", "text": f"{owner}-history"}],
        **extra,
    }


def ask(login, payload, /, headers=None, **params):
    return client.post("/api/assistant/recommend", json=payload, params=params,
                       headers={"Authorization": f"Bearer {login}", **(headers or {})})


def prompt(request):
    return request.data.decode("utf-8")


@pytest.mark.parametrize("question", [RANKING, CHAT])
def test_each_prompt_and_answer_hold_only_the_callers_data(sent, question):
    answers = [ask(uid, body(uid, question)) for uid in ("alice", "bob")]
    assert [answer.json()["source"] for answer in answers] == ["ai", "ai"]
    for own, other, request, answer in zip(("alice", "bob"), ("bob", "alice"), sent, answers, strict=True):
        assert f"{own}-assignment" in prompt(request) and f"{own}-course" in prompt(request)
        assert other not in prompt(request) + answer.text
        # The AI does not need to know who is asking.
        assert not any(detail in prompt(request) for detail in ("uid-", "@jct.ac.il", "Levi"))


@pytest.mark.parametrize("question", [RANKING, CHAT, SCHEDULE, STUDY])
def test_identifiers_sent_by_the_client_change_nothing(sent, question):
    plain = ask("alice", body("alice", question))
    clear_recommendation_cache()
    ids = {"uid": "uid-bob", "userId": "uid-bob", "user_uid": "uid-bob", "email": "bob@jct.ac.il"}
    spoofed = ask("alice", body("alice", question, **ids), headers={"X-User-Id": "uid-bob"}, **ids)

    assert plain.status_code == spoofed.status_code == 200
    if question in (SCHEDULE, STUDY):
        assert sent == [] and plain.json() == spoofed.json()
    else:
        assert prompt(sent[0]) == prompt(sent[1])
    assert "bob" not in spoofed.text


def test_schedule_answers_come_from_the_logged_in_users_schedule():
    for uid, start in (("alice", "09:00"), ("bob", "15:00")):
        lessons = ask(uid, body(uid, SCHEDULE)).json()["lessons"]
        assert [(item["course_name"], item["start_time"]) for item in lessons] == [(f"{uid}-lesson", start)]
    # Alice is free from 11:00 and Bob until 15:00, so the study answers differ too.
    assert ask("alice", body("alice", STUDY)).json()["study"] != ask("bob", body("bob", STUDY)).json()["study"]


def test_identical_requests_of_two_users_do_not_share_the_cache(sent):
    same = body("bob", RANKING, uid="uid-bob")  # Alice copies Bob's request, with his ID
    replies = [ask(name, same).json()["summary"] for name in ("bob", "alice", "bob", "alice")]
    # The repeated questions come from the cache, each from its own user's entry.
    assert replies == ["reply 1", "reply 2", "reply 1", "reply 2"]
    assert len(sent) == 2


def test_a_refused_login_never_reaches_the_ai(sent):
    assert ask("mallory", body("alice", CHAT, uid="uid-alice")).status_code == 401
    assert client.post("/api/assistant/recommend", json=body("alice", CHAT)).status_code == 401
    assert sent == []


@pytest.mark.parametrize("question", [RANKING, CHAT])
@pytest.mark.parametrize("secret", [MOODLE_TOKEN, "moodlemobile://token=c2l0ZTo6OnRva2Vu"])
def test_tokens_are_removed_before_the_prompt(sent, question, secret):
    payload = body("alice", f"{question} הטוקן שלי{secret} תודה", moodleToken=secret,
                   history=[{"role": role, "text": f"wstoken={secret}"} for role in ("user", "assistant")])
    payload["assignments"][0]["wstoken"] = secret
    answer = ask("alice", payload)
    assert answer.json()["source"] == "ai"
    assert "תודה" in prompt(sent[0])
    assert secret not in prompt(sent[0]) + answer.text
    # The key travels in the header only.
    assert AI_KEY not in prompt(sent[0]) + sent[0].full_url + answer.text


@pytest.mark.parametrize("question", [RANKING, CHAT])
def test_provider_errors_leak_nothing_to_the_answer_or_the_log(monkeypatch, caplog, question):
    class BrokenOpener:
        def open(self, request, timeout):
            secrets = f"{request.headers} {prompt(request)}"
            raise urllib.error.HTTPError(secrets, 500, secrets, {}, io.BytesIO(secrets.encode()))

    monkeypatch.setattr(ai_client.urllib.request, "build_opener", lambda *args: BrokenOpener())
    with caplog.at_level(logging.DEBUG):
        answer = ask("alice", body("alice", f"{question} {MOODLE_TOKEN}"))
    assert answer.json()["source"] == "fallback"
    assert "AI call failed" in caplog.text
    assert AI_KEY not in answer.text + caplog.text and MOODLE_TOKEN not in answer.text + caplog.text
    assert "alice-assignment" not in caplog.text


@pytest.mark.parametrize("payload", [
    {"moodleToken": MOODLE_TOKEN},  # no question
    {"question": MOODLE_TOKEN * 20},  # too long
    {"question": CHAT, "history": [{"role": MOODLE_TOKEN, "text": MOODLE_TOKEN}]},
])
def test_an_invalid_request_is_not_repeated_in_the_answer(payload):
    answer = ask("alice", payload)
    assert answer.status_code == 422
    assert answer.json()["detail"][0].keys() == {"type", "loc", "msg"}
    assert MOODLE_TOKEN not in answer.text


def test_a_refused_login_token_is_not_logged(monkeypatch, caplog):
    class NoCredentials(credentials.Base):
        def get_credential(self):
            return AnonymousCredentials()

    monkeypatch.undo()  # use the real login check; it refuses this token without any network
    app = firebase_admin.initialize_app(NoCredentials(), {"projectId": "test"}, name="isolation")
    monkeypatch.setattr(firebase, "get_app", lambda: app)
    try:
        with caplog.at_level(logging.DEBUG):
            assert ask(MOODLE_TOKEN, {"question": CHAT}).status_code == 401
    finally:
        firebase_admin.delete_app(app)
    assert "Login token refused: InvalidIdTokenError" in caplog.text
    assert MOODLE_TOKEN not in caplog.text

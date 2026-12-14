"""AB#207: exercise the authenticated token-check API without calling Moodle."""
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import firebase
from app.main import app
from app.moodle_client import MoodleConnectionError
from app.routers import moodle

client = TestClient(app)


@pytest.fixture(autouse=True)
def logged_in(monkeypatch):
    """Exercise the auth dependency with a fake Firebase token verifier."""
    def verify(token):
        if token != "firebase-token":
            raise HTTPException(401, firebase.NOT_LOGGED_IN)
        return firebase.User(uid="u1", email=None, name=None)

    monkeypatch.setattr(firebase, "verify_id_token", verify)
    return {"Authorization": "Bearer firebase-token"}


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer invalid-firebase-token"}])
def test_connect_requires_valid_login(headers, monkeypatch):
    """Reject missing or invalid Firebase credentials before contacting Moodle."""
    def unexpected_call(token):
        pytest.fail("Unauthenticated callers must not reach Moodle")

    monkeypatch.setattr(moodle, "check_moodle_token", unexpected_call)
    result = client.post("/api/moodle/connect", json={"token": "secret"}, headers=headers)
    assert result.status_code == 401


def test_connect_success_trims_token_and_limits_output(logged_in, monkeypatch):
    """Check the public response contract and token whitespace normalization."""
    def check(token):
        assert token == "secret"
        return 123

    monkeypatch.setattr(moodle, "check_moodle_token", check)
    result = client.post("/api/moodle/connect", json={"token": " secret "}, headers=logged_in)
    assert result.status_code == 200
    assert result.json() is True
    assert result.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("token", ["", "   ", "bad token", "x" * 513, "שלום"])
def test_connect_invalid_token_never_calls_moodle(token, logged_in, monkeypatch):
    """Reject invalid tokens locally with a message that omits their contents."""
    def unexpected_call(token):
        pytest.fail("Invalid input must not reach Moodle")

    monkeypatch.setattr(moodle, "check_moodle_token", unexpected_call)
    result = client.post("/api/moodle/connect", json={"token": token}, headers=logged_in)
    assert result.status_code == 422
    assert "input" not in result.json()


@pytest.mark.parametrize("code", [400, 502, 504])
def test_connect_reports_sanitized_failure(code, logged_in, monkeypatch):
    """Preserve the client's safe error status and message at the API boundary."""
    def failed(token):
        raise MoodleConnectionError(code, "Connection check failed")

    monkeypatch.setattr(moodle, "check_moodle_token", failed)
    result = client.post("/api/moodle/connect", json={"token": "secret"}, headers=logged_in)
    assert result.status_code == code
    assert result.json() == {"detail": "Connection check failed"}
    assert "secret" not in result.text


def test_token_model_masks_value():
    """Representing the request model must mask the token."""
    assert "secret" not in repr(moodle.ConnectRequest(token="secret"))

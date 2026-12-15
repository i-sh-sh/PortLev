"""AB#207: exercise the authenticated token-check API without calling Moodle."""
import base64
import logging
from urllib.parse import quote

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from unittest.mock import Mock

from app import firebase
from app.main import app
from app.moodle_client import MoodleConnectionError
from app.routers import moodle

client = TestClient(app)


@pytest.fixture(autouse=True)
def saved_tokens(monkeypatch):
    """Keep route-only tests independent of Firestore and encryption settings."""
    save = Mock()
    monkeypatch.setattr(moodle, "save_moodle_token", save)
    return save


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


def test_connect_success_trims_token_and_limits_output(logged_in, monkeypatch, saved_tokens):
    """Check the public response contract and token whitespace normalization."""
    def check(token):
        assert token == "secret"
        return 123

    monkeypatch.setattr(moodle, "check_moodle_token", check)
    result = client.post("/api/moodle/connect", json={"token": " secret "}, headers=logged_in)
    assert result.status_code == 200
    assert result.json() is True
    assert result.headers["cache-control"] == "no-store"
    saved_user, saved_token = saved_tokens.call_args.args
    assert saved_user.uid == "u1"
    assert saved_token.get_secret_value() == "secret"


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
def test_connect_reports_sanitized_failure(code, logged_in, monkeypatch, saved_tokens):
    """Preserve the client's safe error status and message at the API boundary."""
    def failed(token):
        raise MoodleConnectionError(code, "Connection check failed")

    monkeypatch.setattr(moodle, "check_moodle_token", failed)
    result = client.post("/api/moodle/connect", json={"token": "secret"}, headers=logged_in)
    assert result.status_code == code
    assert result.json() == {"detail": "Connection check failed"}
    assert "secret" not in result.text
    saved_tokens.assert_not_called()


def test_token_model_masks_value():
    """Representing the request model must mask the token."""
    assert "secret" not in repr(moodle.ConnectRequest(token="secret"))


def mobile_link(payload):
    """Build a synthetic link without using any real credential."""
    return moodle.MOBILE_TOKEN_PREFIX + base64.b64encode(payload.encode()).decode()


@pytest.mark.parametrize("private_token", [None, "private-secret"])
@pytest.mark.parametrize("url_encoded", [False, True])
def test_connect_accepts_mobile_link(logged_in, monkeypatch, saved_tokens, private_token, url_encoded):
    payload = "site-signature:::secret"
    if private_token is not None:
        payload += ":::" + private_token
    link = mobile_link(payload)
    if url_encoded:
        link = moodle.MOBILE_TOKEN_PREFIX + quote(link[len(moodle.MOBILE_TOKEN_PREFIX):], safe="")
    check = Mock(return_value=123)
    monkeypatch.setattr(moodle, "check_moodle_token", check)

    result = client.post("/api/moodle/connect", json={"token": "  " + link + "  "}, headers=logged_in)

    assert result.status_code == 200
    assert result.json() is True
    check.assert_called_once_with("secret")
    saved_user, saved_token = saved_tokens.call_args.args
    assert saved_user.uid == "u1"
    assert saved_token.get_secret_value() == "secret"
    assert "secret" not in result.text
    assert "private-secret" not in result.text


@pytest.mark.parametrize("link", [
    moodle.MOBILE_TOKEN_PREFIX,
    moodle.MOBILE_TOKEN_PREFIX + "not!base64",
    moodle.MOBILE_TOKEN_PREFIX + "%FF",
    moodle.MOBILE_TOKEN_PREFIX + "////",
    moodle.MOBILE_TOKEN_PREFIX + "A" * 4096,
    mobile_link("missing-delimiter"),
    mobile_link(":::secret"),
    mobile_link("site:::"),
    mobile_link("site:::secret:::private:::unexpected"),
    mobile_link("site:::bad token"),
    mobile_link("site:::" + "x" * 513),
])
def test_invalid_mobile_links_never_reach_moodle_or_storage(link, logged_in, monkeypatch, saved_tokens):
    check = Mock()
    monkeypatch.setattr(moodle, "check_moodle_token", check)
    result = client.post("/api/moodle/connect", json={"token": link}, headers=logged_in)
    assert result.status_code == 422
    assert result.headers["cache-control"] == "no-store"
    assert link not in result.text
    assert "secret" not in result.text
    check.assert_not_called()
    saved_tokens.assert_not_called()


@pytest.mark.parametrize("body", [
    {"token": {"value": "TESTCREDENTIALMARKER"}},
    {"token": ["TESTCREDENTIALMARKER"]},
    {"token": None, "extra": "TESTCREDENTIALMARKER"},
    {"extra": "TESTCREDENTIALMARKER"},
    ["TESTCREDENTIALMARKER"],
])
def test_validation_errors_do_not_echo_or_log_credentials(
    body, logged_in, monkeypatch, saved_tokens, caplog
):
    caplog.set_level(logging.DEBUG)
    check = Mock()
    monkeypatch.setattr(moodle, "check_moodle_token", check)
    result = client.post("/api/moodle/connect", json=body, headers=logged_in)
    assert result.status_code == 422
    assert result.headers["cache-control"] == "no-store"
    assert "TESTCREDENTIALMARKER" not in result.text
    assert "TESTCREDENTIALMARKER" not in caplog.text
    assert "input" not in result.json()
    check.assert_not_called()
    saved_tokens.assert_not_called()


def test_malformed_json_does_not_echo_or_log_credentials(logged_in, caplog):
    caplog.set_level(logging.DEBUG)
    result = client.post(
        "/api/moodle/connect",
        content='{"token":"TESTCREDENTIALMARKER",}',
        headers={**logged_in, "Content-Type": "application/json"},
    )
    assert result.status_code == 422
    assert "TESTCREDENTIALMARKER" not in result.text
    assert "TESTCREDENTIALMARKER" not in caplog.text


def test_success_does_not_log_mobile_link_or_extracted_secrets(
    logged_in, monkeypatch, saved_tokens, caplog
):
    caplog.set_level(logging.DEBUG)
    link = mobile_link("site:::TESTCREDENTIALMARKER:::TESTPRIVATESECRET")
    monkeypatch.setattr(moodle, "check_moodle_token", lambda token: 123)
    result = client.post("/api/moodle/connect", json={"token": link}, headers=logged_in)
    assert result.status_code == 200
    for secret in (link, "TESTCREDENTIALMARKER", "TESTPRIVATESECRET", "firebase-token"):
        assert secret not in result.text
        assert secret not in caplog.text

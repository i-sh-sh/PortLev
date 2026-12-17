"""AB#219: plaintext storage with in-memory Firestore and Firebase substitutes."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
# from cryptography.fernet import Fernet  # Deferred encryption tests below.
from fastapi import HTTPException
from fastapi.testclient import TestClient
from google.api_core.exceptions import NotFound
from google.cloud import firestore
from pydantic import SecretStr

from app import firebase, moodle_token_store as store
from app.main import app
from app.moodle_client import MoodleConnectionError
from app.routers import moodle

client = TestClient(app)
ALICE = firebase.User(uid="alice", email=None, name=None)
BOB = firebase.User(uid="bob", email=None, name=None)


class MemoryDocument:
    """Implement only the Firestore operations used by the credential service."""

    def __init__(self, documents, uid):
        self.documents = documents
        self.uid = uid

    def set(self, fields, merge):
        assert merge is True
        profile = self.documents.setdefault(self.uid, {})
        for name, value in fields.items():
            if value is firestore.DELETE_FIELD:
                profile.pop(name, None)
            else:
                profile[name] = value

    def get(self):
        fields = self.documents.get(self.uid)
        return SimpleNamespace(exists=fields is not None, to_dict=lambda: dict(fields))

    def update(self, fields):
        if self.uid not in self.documents:
            raise NotFound("Missing document")
        for name, value in fields.items():
            assert value is firestore.DELETE_FIELD
            self.documents[self.uid].pop(name, None)


@pytest.fixture
def database(monkeypatch):
    documents = {"alice": {"name": "Alice", "email": "alice@example.test"}}
    db = Mock()
    db.collection.return_value.document.side_effect = lambda uid: MemoryDocument(documents, uid)
    monkeypatch.setattr(store, "get_db", lambda: db)
    # monkeypatch.setenv(store.KEY_ENVIRONMENT_VARIABLE, Fernet.generate_key().decode("ascii"))

    def verify(token):
        if token == "alice-login":
            return ALICE
        if token == "bob-login":
            return BOB
        raise HTTPException(401, "Login required")

    monkeypatch.setattr(firebase, "verify_id_token", verify)
    return documents


def connect(token, login="alice-login", **extra_fields):
    return client.post("/api/moodle/connect", json={"token": token, **extra_fields},
                       headers={"Authorization": f"Bearer {login}"})


def test_plaintext_round_trip_preserves_profile(database):
    store.save_moodle_token(ALICE, SecretStr("alice-secret"))
    profile = database["alice"]
    assert profile["moodleToken"] == "alice-secret"
    assert "moodleUrl" not in profile
    assert profile["name"] == "Alice"
    assert profile["moodleConnectedAt"] is firestore.SERVER_TIMESTAMP
    assert store.load_moodle_token(ALICE).get_secret_value() == "alice-secret"
    assert "alice-secret" not in repr(store.load_moodle_token(ALICE))


def test_two_users_can_load_only_their_own_tokens(database):
    store.save_moodle_token(ALICE, SecretStr("alice-secret"))
    store.save_moodle_token(BOB, SecretStr("bob-secret"))
    assert store.load_moodle_token(ALICE).get_secret_value() == "alice-secret"
    assert store.load_moodle_token(BOB).get_secret_value() == "bob-secret"


# def test_copied_ciphertext_is_rejected_for_a_different_owner(database):
#     store.save_moodle_token(ALICE, SecretStr("alice-secret"))
#     database["bob"] = dict(database["alice"])
#     with pytest.raises(store.MoodleTokenStoreError) as error:
#         store.load_moodle_token(BOB)
#     assert error.value.status_code == 503
#     assert "alice-secret" not in str(error.value)


# @pytest.mark.parametrize("key", [None, "invalid-key"])
# def test_missing_or_invalid_key_prevents_writes(database, monkeypatch, key):
#     if key is None:
#         monkeypatch.delenv(store.KEY_ENVIRONMENT_VARIABLE)
#     else:
#         monkeypatch.setenv(store.KEY_ENVIRONMENT_VARIABLE, key)
#     with pytest.raises(store.MoodleTokenStoreError):
#         store.save_moodle_token(ALICE, SecretStr("secret"))
#     assert "moodleToken" not in database["alice"]


# @pytest.mark.parametrize("stored_value", ["plaintext-legacy-token", 123, [], "tampered"])
# def test_unreadable_tokens_fail_closed(database, stored_value):
#     database["alice"]["moodleToken"] = stored_value
#     with pytest.raises(store.MoodleTokenStoreError) as error:
#         store.load_moodle_token(ALICE)
#     assert error.value.status_code == 503


# def test_wrong_key_requires_reconnection(database, monkeypatch):
#     store.save_moodle_token(ALICE, SecretStr("secret"))
#     # monkeypatch.setenv(store.KEY_ENVIRONMENT_VARIABLE, Fernet.generate_key().decode("ascii"))
#     with pytest.raises(store.MoodleTokenStoreError):
#         store.load_moodle_token(ALICE)


@pytest.mark.parametrize("token", [None, ""])
def test_missing_connection_needs_connect(database, token):
    database["bob"] = {"moodleToken": token}
    with pytest.raises(store.MoodleTokenStoreError) as error:
        store.load_moodle_token(BOB)
    assert error.value.status_code == 409


def test_reconnect_clears_expired_status(database):
    database["alice"]["moodleTokenExpiredAt"] = "previous-expiry"
    database["alice"]["moodleUrl"] = "https://old.example.test"
    store.save_moodle_token(ALICE, SecretStr("new-token"))
    assert "moodleTokenExpiredAt" not in database["alice"]
    assert "moodleUrl" not in database["alice"]
    assert store.load_moodle_token(ALICE).get_secret_value() == "new-token"


def test_api_uses_verified_uid_and_replaces_only_its_token(database, monkeypatch):
    monkeypatch.setattr(moodle, "check_moodle_token", lambda token: 123)
    store.save_moodle_token(BOB, SecretStr("bob-secret"))
    result = connect("first", uid="bob")
    assert result.status_code == 200
    assert result.json() is True
    assert connect("replacement").status_code == 200
    assert store.load_moodle_token(ALICE).get_secret_value() == "replacement"
    assert store.load_moodle_token(BOB).get_secret_value() == "bob-secret"


def test_rejected_token_keeps_previous_connection(database, monkeypatch):
    store.save_moodle_token(ALICE, SecretStr("working-token"))
    previous = dict(database["alice"])

    def rejected(token):
        raise MoodleConnectionError(400, "Access rejected")

    monkeypatch.setattr(moodle, "check_moodle_token", rejected)
    assert connect("rejected").status_code == 400
    assert database["alice"] == previous


def test_database_failure_does_not_report_success(database, monkeypatch, caplog):
    monkeypatch.setattr(moodle, "check_moodle_token", lambda token: 123)
    monkeypatch.setattr(store, "get_db", Mock(side_effect=RuntimeError("secret database details")))
    result = connect("secret")
    assert result.status_code == 503
    assert "secret" not in result.text
    assert "secret database details" not in caplog.text
    assert result.headers["cache-control"] == "no-store"


def test_disconnect_is_idempotent_and_preserves_other_users(database):
    store.save_moodle_token(ALICE, SecretStr("alice-secret"))
    store.save_moodle_token(BOB, SecretStr("bob-secret"))
    store.save_moodle_selected_courses(ALICE, [{"id": 42, "fullname": "Course"}])
    for _ in range(2):
        result = client.delete("/api/moodle/connection",
                               headers={"Authorization": "Bearer alice-login"})
        assert result.status_code == 204
        assert not result.content
    assert database["alice"] == {"name": "Alice", "email": "alice@example.test"}
    assert store.load_moodle_token(BOB).get_secret_value() == "bob-secret"
    with pytest.raises(store.MoodleTokenStoreError) as error:
        store.load_moodle_token(ALICE)
    assert error.value.status_code == 409
    store.delete_moodle_token(firebase.User(uid="missing", email=None, name=None))


def test_disconnect_requires_login(database):
    assert client.delete("/api/moodle/connection").status_code == 401


def test_auth_profile_never_exposes_saved_credentials(database, monkeypatch):
    store.save_moodle_token(ALICE, SecretStr("alice-secret"))
    monkeypatch.setattr("app.routers.auth.get_db", store.get_db)
    result = client.get("/api/auth/me", headers={"Authorization": "Bearer alice-login"})
    assert result.status_code == 200
    assert "moodleToken" not in result.json()
    assert "alice-secret" not in result.text
    assert database["alice"]["moodleToken"] not in result.text


def test_plaintext_storage_does_not_require_encryption_key(database, monkeypatch):
    monkeypatch.delenv("MOODLE_TOKEN_ENCRYPTION_KEY", raising=False)
    store.save_moodle_token(ALICE, SecretStr("secret"))
    assert store.load_moodle_token(ALICE).get_secret_value() == "secret"


@pytest.mark.parametrize("value", [123, [], {}])
def test_invalid_stored_token_types_fail_safely(database, value):
    database["alice"]["moodleToken"] = value
    with pytest.raises(store.MoodleTokenStoreError) as error:
        store.load_moodle_token(ALICE)
    assert error.value.status_code == 503


def test_course_preview_saves_extracted_token_for_verified_user(database, monkeypatch):
    import base64
    monkeypatch.setattr(moodle, 'list_courses', lambda token: [{'id': 1, 'fullname': 'Course'}])
    store.save_moodle_token(BOB, SecretStr('bob-secret'))
    link = moodle.MOBILE_TOKEN_PREFIX + base64.b64encode(b'site:::validatedtoken:::private').decode()
    result = client.post('/api/moodle/courses', json={'token': link, 'uid': 'bob'},
                         headers={'Authorization': 'Bearer alice-login'})
    assert result.status_code == 200
    assert store.load_moodle_token(ALICE).get_secret_value() == 'validatedtoken'
    assert store.load_moodle_token(BOB).get_secret_value() == 'bob-secret'
    assert database['alice']['name'] == 'Alice'
    assert 'validatedtoken' not in result.text
    assert result.headers['cache-control'] == 'no-store'


def test_failed_course_preview_preserves_saved_token(database, monkeypatch):
    store.save_moodle_token(ALICE, SecretStr('previous'))
    previous = dict(database['alice'])
    def fail(token):
        raise MoodleConnectionError(400, 'Rejected')
    monkeypatch.setattr(moodle, 'list_courses', fail)
    result = client.post('/api/moodle/courses', json={'token': 'rejected'},
                         headers={'Authorization': 'Bearer alice-login'})
    assert result.status_code == 400
    assert database['alice'] == previous


def test_course_preview_storage_failure_reports_failure(database, monkeypatch):
    monkeypatch.setattr(moodle, 'list_courses', lambda token: [])
    monkeypatch.setattr(store, 'get_db', Mock(side_effect=RuntimeError('private details')))
    result = client.post('/api/moodle/courses', json={'token': 'secret'},
                         headers={'Authorization': 'Bearer alice-login'})
    assert result.status_code == 503
    assert 'secret' not in result.text
    assert 'private details' not in result.text


def test_import_uses_the_verified_users_saved_credential(database, monkeypatch):
    store.save_moodle_token(ALICE, SecretStr('alice-token'))
    store.save_moodle_token(BOB, SecretStr('bob-token'))
    store.save_moodle_selected_courses(ALICE, [{"id": 99, "fullname": "Old course"}])
    store.save_moodle_selected_courses(BOB, [{"id": 13, "fullname": "Bob's course"}])
    exact_name = '  מבני נתונים (א׳) — Data Structures  '
    importer = Mock(return_value={
        'courses': [{'id': 42, 'fullname': exact_name, 'shortname': 'DS'}],
        'assignments': [],
        'partial': False,
    })
    monkeypatch.setattr(moodle, 'import_assignments', importer)
    result = client.post('/api/moodle/import', json={'course_ids': [42], 'uid': 'bob', 'fullname': 'Untrusted name'},
                         headers={'Authorization': 'Bearer alice-login'})
    assert result.status_code == 200
    assert result.headers['cache-control'] == 'no-store'
    assert 'alice-token' not in result.text
    importer.assert_called_once_with('alice-token', [42])
    assert database['alice']['moodleSelectedCourses'] == [{'id': 42, 'fullname': exact_name}]
    assert database['alice']['moodleToken'] == 'alice-token'
    assert database['bob']['moodleSelectedCourses'] == [{'id': 13, 'fullname': "Bob's course"}]


def test_import_requires_a_saved_connection_when_no_token_is_supplied(database, monkeypatch):
    importer = Mock()
    monkeypatch.setattr(moodle, 'import_assignments', importer)
    result = client.post('/api/moodle/import', json={'course_ids': [42]},
                         headers={'Authorization': 'Bearer alice-login'})
    assert result.status_code == 409
    importer.assert_not_called()



def test_failed_import_preserves_course_selection(database, monkeypatch):
    previous = [{'id': 42, 'fullname': 'Existing course'}]
    store.save_moodle_token(ALICE, SecretStr('alice-token'))
    store.save_moodle_selected_courses(ALICE, previous)
    importer = Mock(side_effect=MoodleConnectionError(502, 'Moodle unavailable'))
    monkeypatch.setattr(moodle, 'import_assignments', importer)
    result = client.post('/api/moodle/import', json={'course_ids': [43]},
                         headers={'Authorization': 'Bearer alice-login'})
    assert result.status_code == 502
    assert database['alice']['moodleSelectedCourses'] == previous

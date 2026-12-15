"""Registration (#92) and field validation / duplicate prevention (#94). Owner: ישראל.

Tasks covered: #160, #161, #163, #164, #166.
Uses fakes for Firebase Auth and Firestore so tests run offline in milliseconds.
"""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from firebase_admin import auth as fb_auth

from app.main import app


class FakeQuery:
    def __init__(self, docs):
        self._docs = docs

    def limit(self, n):
        return FakeQuery(self._docs[:n])

    def stream(self):
        return iter(self._docs)


class FakeUsersCollection:
    def __init__(self, users_store, fail_on_set=False):
        self.users_store = users_store
        self.fail_on_set = fail_on_set

    def where(self, field, op, value):
        assert field == "email" and op == "=="
        matches = [doc for doc in self.users_store.values() if doc.get("email") == value]
        return FakeQuery(matches)

    def document(self, uid):
        def _set(data):
            if self.fail_on_set:
                raise RuntimeError("Firestore unavailable")
            self.users_store[uid] = dict(data)

        return SimpleNamespace(set=_set)


class FakeDb:
    def __init__(self, initial_users=None, fail_on_set=False):
        self.users = dict(initial_users or {})
        self.fail_on_set = fail_on_set

    def collection(self, name):
        assert name == "users"
        return FakeUsersCollection(self.users, fail_on_set=self.fail_on_set)


@pytest.fixture
def fake_register_env(monkeypatch):
    auth_users = {}
    deleted_uids = []
    db = FakeDb()
    counter = {"n": 0}

    def fake_create_user(email, password, display_name):
        if any(u["email"] == email for u in auth_users.values()):
            raise fb_auth.EmailAlreadyExistsError("already exists", cause=None, http_response=None)
        counter["n"] += 1
        uid = f"uid-{counter['n']}"
        auth_users[uid] = {"uid": uid, "email": email, "display_name": display_name}
        return SimpleNamespace(uid=uid, email=email, display_name=display_name)

    def fake_delete_user(uid):
        deleted_uids.append(uid)
        auth_users.pop(uid, None)

    monkeypatch.setattr("app.routers.auth.create_auth_user", fake_create_user)
    monkeypatch.setattr("app.routers.auth.delete_auth_user", fake_delete_user)
    monkeypatch.setattr("app.routers.auth.get_db", lambda: db)
    return SimpleNamespace(auth_users=auth_users, deleted_uids=deleted_uids, db=db)


client = TestClient(app)


# ---------- registration (#92, #160, #161, #163) ----------

def test_register_success_creates_auth_user_and_firestore_profile(fake_register_env):
    res = client.post(
        "/api/auth/register",
        json={"name": "ישראל שטיינברג", "email": "Student@g.jct.ac.il", "password": "Password123"},
    )
    assert res.status_code == 201
    body = res.json()
    assert body == {
        "uid": "uid-1",
        "name": "ישראל שטיינברג",
        "email": "student@g.jct.ac.il",
        "hasProfile": True,
    }
    assert "password" not in res.text
    assert "moodleToken" not in res.text

    stored = fake_register_env.db.users["uid-1"]
    assert stored["uid"] == "uid-1"
    assert stored["name"] == "ישראל שטיינברג"
    assert stored["email"] == "student@g.jct.ac.il"
    assert stored["moodleUrl"] == ""
    assert stored["moodleToken"] == ""
    assert stored["moodleConnectedAt"] is None
    assert stored["lastSyncAt"] is None
    assert "createdAt" in stored


def test_register_trims_name_and_normalizes_email(fake_register_env):
    res = client.post(
        "/api/auth/register",
        json={"name": "  דוד כהן  ", "email": "  DAVID@ACAD.JCT.AC.IL ", "password": "strongpass1"},
    )
    assert res.status_code == 201
    assert res.json()["name"] == "דוד כהן"
    assert res.json()["email"] == "david@acad.jct.ac.il"


def test_register_rolls_back_auth_user_if_firestore_fails(fake_register_env):
    fake_register_env.db.fail_on_set = True
    res = client.post(
        "/api/auth/register",
        json={"name": "ישראל שטיינברג", "email": "faildb@g.jct.ac.il", "password": "Password123"},
    )
    assert res.status_code == 500
    assert fake_register_env.deleted_uids == ["uid-1"]
    assert fake_register_env.auth_users == {}


# ---------- validation & duplicate prevention (#94, #164, #166) ----------

@pytest.mark.parametrize("bad_name", ["", "   ", "א"])
def test_register_rejects_empty_or_short_name(fake_register_env, bad_name):
    res = client.post(
        "/api/auth/register",
        json={"name": bad_name, "email": "valid@g.jct.ac.il", "password": "Password123"},
    )
    assert res.status_code == 400
    assert "שם מלא" in res.json()["detail"]
    assert fake_register_env.auth_users == {}


@pytest.mark.parametrize("bad_email", ["", "not-an-email", "user@", "@jct.ac.il", "a b@jct.ac.il"])
def test_register_rejects_invalid_email(fake_register_env, bad_email):
    res = client.post(
        "/api/auth/register",
        json={"name": "ישראל שטיינברג", "email": bad_email, "password": "Password123"},
    )
    assert res.status_code == 400
    assert 'דוא"ל' in res.json()["detail"]
    assert fake_register_env.auth_users == {}


@pytest.mark.parametrize("short_pw", ["", "123", "1234567"])
def test_register_rejects_password_shorter_than_8_chars(fake_register_env, short_pw):
    res = client.post(
        "/api/auth/register",
        json={"name": "ישראל שטיינברג", "email": "valid@g.jct.ac.il", "password": short_pw},
    )
    assert res.status_code == 400
    assert "8" in res.json()["detail"]
    assert fake_register_env.auth_users == {}


def test_register_rejects_duplicate_email_in_firestore(fake_register_env):
    fake_register_env.db.users["existing"] = {
        "uid": "existing",
        "name": "קיים",
        "email": "dup@g.jct.ac.il",
    }
    res = client.post(
        "/api/auth/register",
        json={"name": "חדש", "email": "DUP@g.jct.ac.il", "password": "Password123"},
    )
    assert res.status_code == 409
    assert "כבר רשומה" in res.json()["detail"]
    assert fake_register_env.auth_users == {}


def test_register_rejects_duplicate_email_from_firebase_auth(fake_register_env):
    first = client.post(
        "/api/auth/register",
        json={"name": "ראשון", "email": "same@g.jct.ac.il", "password": "Password123"},
    )
    assert first.status_code == 201

    # Even if Firestore doesn't have the email yet, Firebase Auth must still block duplicates.
    fake_register_env.db.users.clear()
    second = client.post(
        "/api/auth/register",
        json={"name": "שני", "email": "same@g.jct.ac.il", "password": "Password123"},
    )
    assert second.status_code == 409
    assert "כבר רשומה" in second.json()["detail"]

"""Login (#93), logout (#95) and protected routes. Owner: עמית.

Firebase is replaced with fakes, so these tests need no network and no service-account file.
"""
from types import SimpleNamespace

import pytest
from fastapi import APIRouter, Depends
from fastapi.testclient import TestClient
from firebase_admin import auth as fb_auth

from app import firebase
from app.main import app

GOOD = "good-token"
REVOKED = "revoked-token"


# A test-only internal route, so the protection is checked even while the
# real dashboard/moodle routers are still empty.
_probe = APIRouter(prefix="/api/dashboard")


@_probe.get("/_probe")
def _probe_route():
    return {"ok": True}


app.include_router(_probe, dependencies=[Depends(firebase.get_current_user)])


class FakeDoc:
    def __init__(self, data):
        self._data = data
        self.exists = data is not None

    def to_dict(self):
        return self._data


class FakeDb:
    def __init__(self, users):
        self.users = users

    def collection(self, name):
        assert name == "users"
        return SimpleNamespace(
            document=lambda uid: SimpleNamespace(get=lambda: FakeDoc(self.users.get(uid)))
        )


@pytest.fixture
def fake_firebase(monkeypatch):
    revoked = []

    def verify(token, app=None, check_revoked=False, clock_skew_seconds=0):
        assert check_revoked, "tokens must be checked for revocation (#95)"
        if token == GOOD:
            return {"uid": "u1", "email": "student@g.jct.ac.il"}
        if token == REVOKED:
            raise fb_auth.RevokedIdTokenError("revoked")
        raise fb_auth.InvalidIdTokenError("bad token")

    monkeypatch.setattr(firebase, "get_app", lambda: None)
    monkeypatch.setattr(firebase.auth, "verify_id_token", verify)
    monkeypatch.setattr(firebase.auth, "revoke_refresh_tokens", lambda uid, app=None: revoked.append(uid))
    db = FakeDb({"u1": {"name": "עמית", "email": "student@g.jct.ac.il"}})
    monkeypatch.setattr("app.routers.auth.get_db", lambda: db)
    return SimpleNamespace(revoked=revoked, db=db)


client = TestClient(app)


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


# ---------- login (#93) ----------

def test_me_with_valid_token_returns_profile(fake_firebase):
    res = client.get("/api/auth/me", headers=bearer(GOOD))
    assert res.status_code == 200
    assert res.json() == {
        "uid": "u1", "email": "student@g.jct.ac.il", "name": "עמית", "hasProfile": True,
        "moodle": "none",
    }


# ---------- Moodle connection state (sidebar button + expired banner) ----------

def test_me_reports_moodle_connected(fake_firebase):
    fake_firebase.db.users["u1"].update(moodleToken="SECRET-TOKEN")
    res = client.get("/api/auth/me", headers=bearer(GOOD))
    assert res.json()["moodle"] == "connected"
    assert "SECRET-TOKEN" not in res.text


def test_me_reports_moodle_expired(fake_firebase):
    fake_firebase.db.users["u1"].update(moodleToken="SECRET-TOKEN", moodleTokenExpiredAt="2026-12-15T10:00:00Z")
    res = client.get("/api/auth/me", headers=bearer(GOOD))
    assert res.json()["moodle"] == "expired"
    assert "SECRET-TOKEN" not in res.text


def test_expired_mark_without_a_token_means_not_connected(fake_firebase):
    fake_firebase.db.users["u1"].update(moodleToken="", moodleTokenExpiredAt="2026-12-15T10:00:00Z")
    res = client.get("/api/auth/me", headers=bearer(GOOD))
    assert res.json()["moodle"] == "none"


def test_me_without_profile_is_not_connected_to_moodle(fake_firebase):
    fake_firebase.db.users.clear()
    res = client.get("/api/auth/me", headers=bearer(GOOD))
    assert res.json()["moodle"] == "none"


def test_me_never_returns_the_moodle_token(fake_firebase):
    fake_firebase.db.users["u1"].update(moodleUrl="https://moodle.jct.ac.il", moodleToken="SECRET-TOKEN")
    res = client.get("/api/auth/me", headers=bearer(GOOD))
    assert res.status_code == 200
    assert "SECRET-TOKEN" not in res.text
    assert "moodleToken" not in res.json()


def test_me_without_profile_still_works(fake_firebase):
    fake_firebase.db.users.clear()
    res = client.get("/api/auth/me", headers=bearer(GOOD))
    assert res.status_code == 200
    assert res.json()["hasProfile"] is False


def test_me_without_token_is_refused(fake_firebase):
    res = client.get("/api/auth/me")
    assert res.status_code == 401


def test_bad_token_gets_the_same_generic_message(fake_firebase):
    no_token = client.get("/api/auth/me")
    bad_token = client.get("/api/auth/me", headers=bearer("garbage"))
    assert bad_token.status_code == 401
    assert bad_token.json()["detail"] == no_token.json()["detail"] == firebase.NOT_LOGGED_IN


# ---------- protected internal routes (#93) ----------

def test_internal_route_needs_login(fake_firebase):
    assert client.get("/api/dashboard/_probe").status_code == 401
    assert client.get("/api/dashboard/_probe", headers=bearer(GOOD)).status_code == 200


def test_health_and_docs_stay_public(fake_firebase):
    assert client.get("/api/health").status_code == 200


# ---------- logout (#95) ----------

def test_logout_revokes_the_users_tokens(fake_firebase):
    res = client.post("/api/auth/logout", headers=bearer(GOOD))
    assert res.status_code == 204
    assert fake_firebase.revoked == ["u1"]


def test_logout_needs_login(fake_firebase):
    assert client.post("/api/auth/logout").status_code == 401
    assert fake_firebase.revoked == []


def test_revoked_token_cannot_be_reused(fake_firebase):
    assert client.get("/api/auth/me", headers=bearer(REVOKED)).status_code == 401
    assert client.get("/api/dashboard/_probe", headers=bearer(REVOKED)).status_code == 401

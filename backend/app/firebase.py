"""Firebase Admin SDK setup: Firestore access and checking who is logged in.

Owner: עמית (Firebase setup, #93 login, #95 logout).

How login works (decided in the team group, 03.12):
  1. The browser signs in with Firebase Auth (email + password) and gets an ID token.
  2. Every request to our API sends it as `Authorization: Bearer <ID token>`.
  3. The server checks the token here and gets the user's uid. There is no Sessions table:
     Firebase is the session store.

Routes that need a logged-in user take `user: CurrentUser` (or the whole router gets
`dependencies=[Depends(get_current_user)]`, as main.py does).
"""
import logging
from dataclasses import dataclass
from threading import Lock
from typing import Annotated

import firebase_admin
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from firebase_admin import auth, credentials, firestore

from app import config

# One generic message for every auth failure, so a caller learns nothing
# about why the token was refused (#93: don't reveal whether an account exists).
NOT_LOGGED_IN = "נדרשת התחברות"

# The caller only sees NOT_LOGGED_IN; the server log keeps the real reason for debugging.
# Never log the token itself.
log = logging.getLogger("uvicorn.error")

# Allowed difference between this server's clock and Google's when checking tokens (max 60).
CLOCK_SKEW_SECONDS = 10

_app_lock = Lock()
_app: firebase_admin.App | None = None

def get_app() -> firebase_admin.App:
    """Start the Firebase Admin app once, from the service-account file in config."""
    global _app
    # Several authenticated requests can arrive together when the server starts.
    with _app_lock:
        if _app is None:
            options = {"projectId": config.FIREBASE_PROJECT_ID} if config.FIREBASE_PROJECT_ID else None
            if config.FIREBASE_CREDENTIALS:
                cred = credentials.Certificate(config.FIREBASE_CREDENTIALS)
            else:
                # Falls back to Application Default Credentials (e.g. gcloud login on a dev machine).
                cred = credentials.ApplicationDefault()
            _app = firebase_admin.initialize_app(cred, options)
        return _app


def get_db():
    """Firestore client. Collections are described in docs/firestore-schema.md."""
    return firestore.client(app=get_app())


@dataclass(frozen=True)
class User:
    uid: str
    email: str | None
    name: str | None


def verify_id_token(token: str) -> User:
    """Check a Firebase ID token and return who it belongs to.

    check_revoked=True makes logout (#95) take effect at once: after
    POST /api/auth/logout revokes the user's tokens, a copied token stops working
    even though it has not expired yet.
    """
    try:
        # clock_skew_seconds: a token checked right after sign-in was refused as
        # "used too early" when this machine's clock ran ~2 s behind Google's.
        claims = auth.verify_id_token(
            token, app=get_app(), check_revoked=True, clock_skew_seconds=CLOCK_SKEW_SECONDS
        )
    except (auth.InvalidIdTokenError, auth.ExpiredIdTokenError, auth.RevokedIdTokenError,
            auth.UserDisabledError, auth.CertificateFetchError, ValueError) as exc:
        # Google's message can end with ": <the token itself>", so only its first part is logged.
        log.warning("Login token refused: %s: %s", type(exc).__name__, str(exc).split(":")[0])
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, NOT_LOGGED_IN) from exc
    return User(uid=claims["uid"], email=claims.get("email"), name=claims.get("name"))


_bearer = HTTPBearer(auto_error=False)


def get_current_user(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    """FastAPI dependency: the logged-in user, or 401 if there is no valid token (#93)."""
    if creds is None or creds.scheme.lower() != "bearer" or not creds.credentials:
        log.info("Request without a login token")
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, NOT_LOGGED_IN, headers={"WWW-Authenticate": "Bearer"}
        )
    return verify_id_token(creds.credentials)


CurrentUser = Annotated[User, Depends(get_current_user)]


def revoke_sessions(uid: str) -> None:
    """Invalidate every token the user has, on every device (#95 logout)."""
    auth.revoke_refresh_tokens(uid, app=get_app())


def create_auth_user(email: str, password: str, display_name: str):
    """Create a new user in Firebase Authentication (#92 register)."""
    return auth.create_user(
        email=email,
        password=password,
        display_name=display_name,
        app=get_app(),
    )


def delete_auth_user(uid: str) -> None:
    """Delete a Firebase Auth user (used to roll back if profile creation fails)."""
    auth.delete_user(uid, app=get_app())

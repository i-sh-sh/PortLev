"""Encrypted, server-only Moodle credentials for the verified Firebase user.

Never expose load_moodle_token through an API response. Call it only after the
request's Firebase identity has been verified. Firestore client access to users
must be denied; the Admin SDK used here bypasses those client security rules.
"""
import json
import os

from cryptography.fernet import Fernet, InvalidToken
from google.cloud import firestore
from google.api_core.exceptions import NotFound
from pydantic import SecretStr

from app.firebase import User, get_db

MOODLE_URL = "https://moodle.jct.ac.il"
KEY_ENVIRONMENT_VARIABLE = "MOODLE_TOKEN_ENCRYPTION_KEY"


class MoodleTokenStoreError(Exception):
    """A safe, user-facing failure without credentials or database details."""

    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


def _cipher() -> Fernet:
    """Require an explicitly configured key; never generate one at startup."""
    try:
        return Fernet(os.environ[KEY_ENVIRONMENT_VARIABLE].encode("ascii"))
    except (KeyError, ValueError, UnicodeError):
        raise MoodleTokenStoreError(503, "שמירת החיבור למודל אינה מוגדרת בשרת") from None


def save_moodle_token(user: User, token: SecretStr) -> None:
    """Atomically replace this user's encrypted credential, preserving profile fields.

    The caller must validate the token with Moodle before invoking this function.
    Bind the encrypted payload to the Firebase UID to reject copied credentials
    if ciphertext is accidentally moved to another user's document.
    """
    payload = json.dumps({"uid": user.uid, "token": token.get_secret_value()})
    encrypted_token = _cipher().encrypt(payload.encode("utf-8")).decode("ascii")
    try:
        get_db().collection("users").document(user.uid).set({
            "moodleToken": encrypted_token,
            "moodleUrl": MOODLE_URL,
            "moodleConnectedAt": firestore.SERVER_TIMESTAMP,
        }, merge=True)
    except Exception:
        raise MoodleTokenStoreError(503, "לא ניתן לשמור את החיבור למודל. נסו שוב") from None


def load_moodle_token(user: User) -> SecretStr:
    """Decrypt only the verified caller's credential for a server-side Moodle call."""
    try:
        document = get_db().collection("users").document(user.uid).get()
        profile = document.to_dict() if document.exists else {}
    except Exception:
        raise MoodleTokenStoreError(503, "לא ניתן לטעון את החיבור למודל. נסו שוב") from None

    encrypted_token = profile.get("moodleToken")
    if encrypted_token is None:
        raise MoodleTokenStoreError(409, "יש לחבר את חשבון המודל לפני הסנכרון")

    cipher = _cipher()
    try:
        payload = json.loads(cipher.decrypt(encrypted_token.encode("ascii")))
        if payload["uid"] != user.uid:
            raise ValueError("Credential owner mismatch")
        token = payload["token"]
        if not isinstance(token, str) or not token:
            raise ValueError("Invalid credential payload")
    except (InvalidToken, ValueError, UnicodeError, TypeError, KeyError, AttributeError):
        raise MoodleTokenStoreError(503, "לא ניתן לקרוא את החיבור השמור למודל. חברו מחדש") from None
    return SecretStr(token)


def delete_moodle_token(user: User) -> None:
    """Disconnect Moodle without deleting the profile or signing out of PortLev."""
    try:
        get_db().collection("users").document(user.uid).update({
            "moodleToken": firestore.DELETE_FIELD,
            "moodleUrl": firestore.DELETE_FIELD,
            "moodleConnectedAt": firestore.DELETE_FIELD,
            "lastSyncAt": firestore.DELETE_FIELD,
        })
    except NotFound:
        # Disconnect is idempotent, including for users without a profile yet.
        return
    except Exception:
        raise MoodleTokenStoreError(503, "לא ניתן לנתק את חשבון המודל. נסו שוב") from None

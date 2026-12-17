"""Server-only Moodle credentials (encryption deferred) for the verified Firebase user.

Never expose load_moodle_token through an API response. Call it only after the
request's Firebase identity has been verified. Firestore client access to users
must be denied; the Admin SDK used here bypasses those client security rules.
"""
# Encryption deferred to the next task. Keep this code for that implementation.
# import json
# import os

# from cryptography.fernet import Fernet, InvalidToken
from google.cloud import firestore
from google.api_core.exceptions import NotFound
from pydantic import SecretStr

from app.firebase import User, get_db

# KEY_ENVIRONMENT_VARIABLE = "MOODLE_TOKEN_ENCRYPTION_KEY"


class MoodleTokenStoreError(Exception):
    """A safe, user-facing failure without credentials or database details."""

    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


# def _cipher() -> Fernet:
#     """Require an explicitly configured key; never generate one at startup."""
#     try:
#         return Fernet(os.environ[KEY_ENVIRONMENT_VARIABLE].encode("ascii"))
#     except (KeyError, ValueError, UnicodeError):
#         raise MoodleTokenStoreError(503, "שמירת החיבור למודל אינה מוגדרת בשרת") from None
#

def save_moodle_token(user: User, token: SecretStr) -> None:
    """Replace this user's plaintext credential, preserving profile fields.

    The caller must validate the token with Moodle before invoking this function.
    Encryption is deferred. The verified Firebase UID selects the owner document.
    """
    # Future encryption:
    # payload = json.dumps({"uid": user.uid, "token": token.get_secret_value()})
    # encrypted_token = _cipher().encrypt(payload.encode("utf-8")).decode("ascii")
    # Store encrypted_token below when encryption is restored.
    try:
        get_db().collection("users").document(user.uid).set({
            "moodleToken": token.get_secret_value(),
            # Remove the old per-user URL when reconnecting an existing account.
            "moodleUrl": firestore.DELETE_FIELD,
            "moodleConnectedAt": firestore.SERVER_TIMESTAMP,
            "moodleTokenExpiredAt": firestore.DELETE_FIELD,
        }, merge=True)
    except Exception:
        raise MoodleTokenStoreError(503, "לא ניתן לשמור את החיבור למודל. נסו שוב") from None


def load_moodle_token(user: User) -> SecretStr:
    """Load only the verified caller's credential for a server-side Moodle call."""
    try:
        document = get_db().collection("users").document(user.uid).get()
        profile = document.to_dict() if document.exists else {}
    except Exception:
        raise MoodleTokenStoreError(503, "לא ניתן לטעון את החיבור למודל. נסו שוב") from None

    stored_token = profile.get("moodleToken")
    if stored_token in (None, ""):
        raise MoodleTokenStoreError(409, "יש לחבר את חשבון המודל לפני הסנכרון")

    # Future decryption and encrypted-owner validation:
    # cipher = _cipher()
    # try:
    #     payload = json.loads(cipher.decrypt(stored_token.encode("ascii")))
    #     if payload["uid"] != user.uid:
    #         raise ValueError("Credential owner mismatch")
    #     token = payload["token"]
    #     if not isinstance(token, str) or not token:
    #         raise ValueError("Invalid credential payload")
    # except (InvalidToken, ValueError, UnicodeError, TypeError, KeyError, AttributeError):
    #     raise MoodleTokenStoreError(503, "לא ניתן לקרוא את החיבור השמור למודל. חברו מחדש") from None
    if not isinstance(stored_token, str):
        raise MoodleTokenStoreError(503, "לא ניתן לקרוא את החיבור השמור למודל. חברו מחדש")
    return SecretStr(stored_token)


def save_moodle_selected_courses(user: User, courses: list[dict]) -> None:
    """Replace the course selection with IDs and exact names returned by Moodle."""
    selection = [{"id": course["id"], "fullname": course["fullname"]} for course in courses]
    try:
        get_db().collection("users").document(user.uid).set({
            "moodleSelectedCourses": selection,
        }, merge=True)
    except Exception:
        raise MoodleTokenStoreError(503, "לא ניתן לשמור את בחירת הקורסים. נסו שוב") from None


def delete_moodle_token(user: User) -> None:
    """Disconnect Moodle without deleting the profile or signing out of PortLev."""
    try:
        get_db().collection("users").document(user.uid).update({
            "moodleToken": firestore.DELETE_FIELD,
            "moodleUrl": firestore.DELETE_FIELD,
            "moodleConnectedAt": firestore.DELETE_FIELD,
            "moodleTokenExpiredAt": firestore.DELETE_FIELD,
            "lastSyncAt": firestore.DELETE_FIELD,
            "moodleSelectedCourses": firestore.DELETE_FIELD,
        })
    except NotFound:
        # Disconnect is idempotent, including for users without a profile yet.
        return
    except Exception:
        raise MoodleTokenStoreError(503, "לא ניתן לנתק את חשבון המודל. נסו שוב") from None

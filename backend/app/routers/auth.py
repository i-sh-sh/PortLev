"""User management (Epic #159). Prefix: /api/auth

Owners:
  ישראל — register (#92), field validation / no duplicate accounts (#94)
  עמית  — login (#93), logout + session cleanup (#95), protect internal pages

Firebase Auth handles passwords on the client. The browser sends its Firebase ID token
with every request, and app/firebase.py checks it (there is no Sessions table).
The backend keeps the user profile in the Firestore `users` collection (see docs/firestore-schema.md).
"""
import re

from fastapi import APIRouter, HTTPException, Response, status
from firebase_admin import auth as fb_auth
from firebase_admin import firestore
from pydantic import BaseModel

from app.firebase import (
    CurrentUser,
    create_auth_user,
    delete_auth_user,
    get_db,
    revoke_sessions,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_MIN_PASSWORD_LEN = 8
_MIN_NAME_LEN = 2
_MAX_NAME_LEN = 100


class RegisterRequest(BaseModel):
    name: str = ""
    email: str = ""
    password: str = ""


# ---------- עמית: login (#93) ----------

def moodle_status(profile: dict) -> str:
    """The Moodle connection state the browser may see: "none", "connected" or "expired".

    Only this word leaves the server, never the token itself (docs/firestore-schema.md).
    "expired" means the Moodle sync (אוראל, #66) found that Moodle rejects the saved token
    and set `moodleTokenExpiredAt`; connecting again clears it.
    """
    if not profile.get("moodleToken"):
        return "none"
    if profile.get("moodleTokenExpiredAt"):
        return "expired"
    return "connected"


@router.get("/me")
def me(user: CurrentUser):
    """Who is logged in. The login page calls this right after Firebase sign-in,
    to confirm the server accepts the token before opening the dashboard."""
    profile = get_db().collection("users").document(user.uid).get()
    data = profile.to_dict() if profile.exists else {}
    return {
        "uid": user.uid,
        "email": user.email,
        # The profile is written at registration (#92). Until then, fall back to the token.
        "name": data.get("name") or user.name,
        "hasProfile": profile.exists,
        # Drives the sidebar button and the "connection expired" banner.
        "moodle": moodle_status(data),
    }


# ---------- עמית: logout (#95) ----------

@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(user: CurrentUser):
    """Revoke all of the user's tokens, so a copied token can't be used after logout.
    The browser then signs out of Firebase and clears its own data."""
    revoke_sessions(user.uid)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- ישראל: register (#92, #94) ----------

def _validate_register_input(name: str, email: str, password: str) -> tuple[str, str]:
    """Validate and normalize registration fields, raising 400 with a Hebrew message (#94)."""
    clean_name = name.strip()
    clean_email = email.strip().lower()

    if len(clean_name) < _MIN_NAME_LEN:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "יש להזין שם מלא (לפחות 2 תווים)",
        )
    if len(clean_name) > _MAX_NAME_LEN:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "השם המלא ארוך מדי (עד 100 תווים)",
        )
    if not clean_email or not _EMAIL_RE.match(clean_email):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            'יש להזין כתובת דוא"ל תקינה',
        )
    if len(password) < _MIN_PASSWORD_LEN:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "הסיסמה חייבת להכיל לפחות 8 תווים",
        )
    if len(password) > 128:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "הסיסמה ארוכה מדי",
        )
    return clean_name, clean_email


def _email_exists_in_users(db, email: str) -> bool:
    """Check if a user profile with this email already exists in Firestore `users` (#160, #164)."""
    users_col = db.collection("users")
    if hasattr(users_col, "where"):
        matches = list(users_col.where("email", "==", email).limit(1).stream())
        return len(matches) > 0
    return False


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest):
    """Create a new student account in Firebase Auth and write their `users/{uid}` profile (#92, #94)."""
    clean_name, clean_email = _validate_register_input(
        payload.name, payload.email, payload.password
    )
    db = get_db()

    if _email_exists_in_users(db, clean_email):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            'כתובת הדוא"ל כבר רשומה במערכת',
        )

    try:
        fb_user = create_auth_user(
            email=clean_email,
            password=payload.password,
            display_name=clean_name,
        )
    except fb_auth.EmailAlreadyExistsError as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            'כתובת הדוא"ל כבר רשומה במערכת',
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "אחד או יותר מהפרטים שהוזנו אינם תקינים",
        ) from exc

    profile_doc = {
        "uid": fb_user.uid,
        "name": clean_name,
        "email": clean_email,
        "createdAt": firestore.SERVER_TIMESTAMP,
        "moodleUrl": "",
        "moodleToken": "",
        "moodleConnectedAt": None,
        "lastSyncAt": None,
    }

    try:
        db.collection("users").document(fb_user.uid).set(profile_doc)
    except Exception as exc:
        # Roll back Auth account so we never leave orphan users without a profile.
        try:
            delete_auth_user(fb_user.uid)
        except Exception:
            pass
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "אירעה שגיאה בשמירת הפרופיל. נסו שוב",
        ) from exc

    return {
        "uid": fb_user.uid,
        "name": clean_name,
        "email": clean_email,
        "hasProfile": True,
    }

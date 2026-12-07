"""User management (Epic #159). Prefix: /api/auth

Owners:
  ישראל — register (#92), field validation / no duplicate accounts (#94)
  עמית  — login (#93), logout + session cleanup (#95), protect internal pages

Firebase Auth handles passwords on the client. The browser sends its Firebase ID token
with every request, and app/firebase.py checks it (there is no Sessions table).
The backend keeps the user profile in the Firestore `users` collection (see docs/firestore-schema.md).
"""
from fastapi import APIRouter, Response, status

from app.firebase import CurrentUser, get_db, revoke_sessions

router = APIRouter(prefix="/api/auth", tags=["auth"])


# ---------- עמית: login (#93) ----------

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
    }


# ---------- עמית: logout (#95) ----------

@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(user: CurrentUser):
    """Revoke all of the user's tokens, so a copied token can't be used after logout.
    The browser then signs out of Firebase and clears its own data."""
    revoke_sessions(user.uid)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- ישראל: register (#92, #94) goes below ----------

"""User management (Epic #159). Prefix: /api/auth

Owners:
  ישראל — register (#92), field validation / no duplicate accounts (#94)
  עמית  — login (#93), logout + session cleanup (#95), protect internal pages

Firebase Auth handles passwords and sessions on the client.
The backend keeps the user profile in the Firestore `users` collection (see docs/firestore-schema.md).
"""
from fastapi import APIRouter

router = APIRouter(prefix="/api/auth", tags=["auth"])

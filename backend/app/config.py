"""Settings read from environment variables (.env, loaded by docker compose)."""
import os

FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")
FIREBASE_PROJECT_ID = os.getenv("FIREBASE_PROJECT_ID", "")
# Path inside the container to the service-account JSON (mounted from ./secrets).
FIREBASE_CREDENTIALS = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "")

# Shared AI service defaults (AB#273). Secrets stay in env vars only.
AI_PROVIDER = os.getenv("AI_PROVIDER", "gemini")
AI_BASE_URL = os.getenv("AI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta")
AI_MODEL = os.getenv("AI_MODEL", "gemini-3.5-flash-lite")
AI_VISION_MODEL = os.getenv("AI_VISION_MODEL", AI_MODEL)
AI_TIMEOUT_SECONDS = os.getenv("AI_TIMEOUT_SECONDS", "20")


"""PortLev API entry point. Feature code goes in app/routers/, not here."""
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import config
from app.firebase import get_current_user
from app.routers import assistant, auth, dashboard, moodle, moodle_overrides, moodle_preferences, schedule

app = FastAPI(title="PortLev API", version="0.2.0")  # keep in sync with CHANGELOG.md

app.add_middleware(
    CORSMiddleware,
    allow_origins=[config.FRONTEND_ORIGIN],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
# Internal pages: every route here needs a logged-in user, or it answers 401 (#93).
login_required = [Depends(get_current_user)]
app.include_router(moodle.router, dependencies=login_required)
app.include_router(moodle_preferences.router, dependencies=login_required)
app.include_router(moodle_overrides.router, dependencies=login_required)
app.include_router(dashboard.router, dependencies=login_required)
app.include_router(schedule.router, dependencies=login_required)
app.include_router(assistant.router, dependencies=login_required)


@app.get("/api/health")
def health():
    """Infrastructure check: the frontend start screen calls this."""
    return {"status": "ok"}

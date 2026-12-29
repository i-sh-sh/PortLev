"""PortLev API entry point. Feature code goes in app/routers/, not here."""
from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import config
from app.firebase import get_current_user
from app.routers import (
    assistant, auth, dashboard, monitoring, moodle, moodle_overrides, moodle_preferences, schedule,
)

app = FastAPI(title="PortLev API", version="0.4.0")  # keep in sync with CHANGELOG.md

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
# No login: it answers only requests that come from the server itself (AB#215).
app.include_router(monitoring.router)


@app.exception_handler(RequestValidationError)
def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Say what is wrong with a request without repeating what was sent, e.g. a token (AB#213)."""
    errors = [{key: error[key] for key in ("type", "loc", "msg")} for error in exc.errors()]
    return JSONResponse({"detail": errors}, status_code=422)


@app.get("/api/health")
def health():
    """Infrastructure check: the frontend start screen calls this."""
    return {"status": "ok"}

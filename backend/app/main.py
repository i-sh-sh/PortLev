"""PortLev API entry point. Feature code goes in app/routers/, not here."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import config
from app.routers import auth, dashboard, moodle

app = FastAPI(title="PortLev API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[config.FRONTEND_ORIGIN],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(moodle.router)
app.include_router(dashboard.router)


@app.get("/api/health")
def health():
    """Infrastructure check: the frontend start screen calls this."""
    return {"status": "ok"}

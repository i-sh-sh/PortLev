"""Assistant numbers and an availability check, for whoever runs the server (AB#215)."""
from fastapi import APIRouter, Depends, HTTPException, Request

from app.ai_monitoring import monitor
from app.assistant_context import AssistantRecommendRequest
from app.routers.assistant import answer_question


def only_from_the_server(request: Request) -> None:
    """The site has no admin role, so only someone already inside the server may read this."""
    if request.client is None or request.client.host not in ("127.0.0.1", "::1"):
        raise HTTPException(403, "אין הרשאה")


router = APIRouter(prefix="/api/monitoring", tags=["monitoring"], dependencies=[Depends(only_from_the_server)])


@router.get("")
def read_numbers() -> dict:
    return monitor.summary()


@router.post("/check")
def check_assistant() -> dict:
    """Ask a fixed question the way a student would. Not counted, so it cannot hide failures of students."""
    result = answer_question(AssistantRecommendRequest(question="שלום"), uid="availability-check")
    return {"available": result.source == "ai"}

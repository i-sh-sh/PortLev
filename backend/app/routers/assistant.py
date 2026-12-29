"""Academic Assistant API routes (Epic #1, US #5 - AB#175, AB#176)."""
from fastapi import APIRouter, Response

from app.assistant_context import (
    AssistantRecommendRequest,
    AssistantRecommendResponse,
    build_assignment_context,
)
from app.assistant_ranking import recommend_assignments
from app.firebase import CurrentUser

router = APIRouter(prefix="/api/assistant", tags=["assistant"])


@router.post("/recommend", response_model=AssistantRecommendResponse)
def recommend(
    body: AssistantRecommendRequest,
    user: CurrentUser,
    response: Response,
) -> AssistantRecommendResponse:
    """Return prioritized open assignments for the authenticated user."""
    response.headers["Cache-Control"] = "no-store"
    context = build_assignment_context(user_uid=user.uid, request=body)
    return recommend_assignments(context, max_items=body.max_items)

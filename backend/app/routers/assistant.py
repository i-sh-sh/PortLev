"""Academic Assistant API routes (Epic #1, US #5 & US #10 - AB#175, AB#176, AB#198)."""
from fastapi import APIRouter, HTTPException, Response

from app.assistant_context import (
    AssistantRecommendRequest,
    AssistantRecommendResponse,
    build_assignment_context,
)
from app.assistant_ranking import recommend_assignments
from app.assistant_schedule import (
    ScheduleQueryError,
    answer_schedule_question,
    detect_schedule_query,
)
from app.firebase import CurrentUser
from app.schedule_service import get_user_schedule

router = APIRouter(prefix="/api/assistant", tags=["assistant"])


@router.post("/recommend", response_model=AssistantRecommendResponse)
def recommend(
    body: AssistantRecommendRequest,
    user: CurrentUser,
    response: Response,
) -> AssistantRecommendResponse:
    """Route schedule questions through the shared read service, or prioritize assignments."""
    response.headers["Cache-Control"] = "no-store"

    schedule_query = detect_schedule_query(body.question)
    if schedule_query is not None:
        try:
            return answer_schedule_question(
                schedule_query,
                read_schedule=lambda start, end: get_user_schedule(user.uid, start, end),
            )
        except ScheduleQueryError as exc:
            raise HTTPException(503, str(exc), headers={"Cache-Control": "no-store"}) from None

    context = build_assignment_context(user_uid=user.uid, request=body)
    return recommend_assignments(context, max_items=body.max_items)

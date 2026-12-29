"""Academic Assistant API routes (Epic #1, US #5, US #7, US #8 & US #10 - AB#175, AB#176, AB#191, AB#198)."""
from fastapi import APIRouter, HTTPException, Response

from app.assistant_context import (
    AssistantRecommendRequest,
    AssistantRecommendResponse,
    build_assignment_context,
)
from app.assistant_ranking import (
    chat_with_assistant,
    is_assignment_priority_question,
    recommend_assignments,
)
from app.assistant_schedule import (
    ScheduleQueryError,
    answer_schedule_question,
    detect_schedule_query,
)
from app.assistant_study import detect_study_query, recommend_study_time
from app.firebase import CurrentUser, get_db
from app.schedule_store import ScheduleStore

router = APIRouter(prefix="/api/assistant", tags=["assistant"])


@router.post("/recommend", response_model=AssistantRecommendResponse)
def recommend(
    body: AssistantRecommendRequest,
    user: CurrentUser,
    response: Response,
) -> AssistantRecommendResponse:
    """Route study-window, schedule, prioritized assignment, or free-form academic chat questions."""
    response.headers["Cache-Control"] = "no-store"

    # Checked first: "free time between lessons" also contains the word "lessons".
    study_query = detect_study_query(body.question)
    if study_query is not None:
        context = build_assignment_context(user_uid=user.uid, request=body)
        store = ScheduleStore(get_db(), user.uid)
        try:
            return recommend_study_time(study_query, context, read_snapshot=store.read_snapshot)
        except ScheduleQueryError as exc:
            raise HTTPException(503, str(exc), headers={"Cache-Control": "no-store"}) from None

    schedule_query = detect_schedule_query(body.question)
    if schedule_query is not None:
        store = ScheduleStore(get_db(), user.uid)
        try:
            return answer_schedule_question(schedule_query, read_snapshot=store.read_snapshot)
        except ScheduleQueryError as exc:
            raise HTTPException(503, str(exc), headers={"Cache-Control": "no-store"}) from None

    context = build_assignment_context(user_uid=user.uid, request=body)
    if is_assignment_priority_question(body.question):
        return recommend_assignments(context, max_items=body.max_items)
    return chat_with_assistant(context, history=body.history)

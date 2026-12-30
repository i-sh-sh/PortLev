"""Academic Assistant API routes (Epic #1, US #5, US #7, US #8 & US #10 - AB#175, AB#176, AB#191, AB#198)."""
import time

from fastapi import APIRouter, HTTPException, Response

from app.ai_monitoring import monitor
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
from app.schedule_service import get_user_schedule

router = APIRouter(prefix="/api/assistant", tags=["assistant"])


def _only_own_courses(body: AssistantRecommendRequest, uid: str) -> AssistantRecommendRequest:
    """Drop assignments of courses this student did not import from Moodle (AB#213)."""
    if not body.assignments:
        return body
    try:
        profile = get_db().collection("users").document(uid).get().to_dict() or {}
    except Exception:
        raise HTTPException(503, "לא ניתן לטעון את רשימת הקורסים. נסו שוב.",
                            headers={"Cache-Control": "no-store"}) from None
    own = {course["id"] for course in profile.get("moodleSelectedCourses", [])}
    if not own:  # after disconnecting Moodle there is no list to compare to
        return body
    return body.model_copy(update={"assignments": [a for a in body.assignments if a.course_id in own]})


@router.post("/recommend", response_model=AssistantRecommendResponse)
def recommend(
    body: AssistantRecommendRequest,
    user: CurrentUser,
    response: Response,
) -> AssistantRecommendResponse:
    """Answer the question and count whether the answer was useful to the student (AB#215)."""
    response.headers["Cache-Control"] = "no-store"
    started = time.monotonic()
    available = backup = False
    try:
        result = answer_question(body, user.uid)
        # Lesson and study answers never use the AI, so "fallback" is normal for them.
        backup = result.source == "fallback" and result.intent in ("assignments", "chat")
        # A backup ranking is a full answer. The backup chat reply only says "I cannot answer now".
        available = not (backup and result.intent == "chat")
        return result
    finally:
        monitor.record_answer(available, backup, time.monotonic() - started)


def answer_question(body: AssistantRecommendRequest, uid: str) -> AssistantRecommendResponse:
    """Route study-window, schedule (via shared read service), prioritized assignment, or free-form chat questions."""
    # Checked first: "free time between lessons" also contains the word "lessons".
    study_query = detect_study_query(body.question)
    if study_query is not None:
        context = build_assignment_context(user_uid=uid, request=_only_own_courses(body, uid))
        try:
            return recommend_study_time(
                study_query, context,
                read_schedule=lambda start, end: get_user_schedule(uid, start, end),
            )
        except ScheduleQueryError as exc:
            raise HTTPException(503, str(exc), headers={"Cache-Control": "no-store"}) from None

    schedule_query = detect_schedule_query(body.question)
    if schedule_query is not None:
        try:
            return answer_schedule_question(
                schedule_query,
                read_schedule=lambda start, end: get_user_schedule(uid, start, end),
            )
        except ScheduleQueryError as exc:
            raise HTTPException(503, str(exc), headers={"Cache-Control": "no-store"}) from None

    context = build_assignment_context(user_uid=uid, request=_only_own_courses(body, uid))
    if is_assignment_priority_question(body.question):
        return recommend_assignments(context, max_items=body.max_items)
    return chat_with_assistant(context, history=body.history)

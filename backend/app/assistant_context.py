"""Request/response DTOs and secure user-scoped context builder for the Academic Assistant (AB#175).

Builds a sanitized assignment context strictly scoped to the verified Firebase
user (`user.uid`). Any extra fields such as tokens, credentials, or spoofed user
IDs are ignored at validation time and never forwarded to the AI service.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import re
from typing import Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator

ALLOWED_STATUSES = frozenset({"submitted", "new", "draft", "reopened", "unknown"})
DEFAULT_COURSE_NAME = "קורס ללא שם"

# A Moodle token is 32 hex characters, alone or inside the Moodle app's login link.
# It must have a letter other than b, so long decimal and binary numbers (0b101...) are kept.
MOODLE_TOKEN = re.compile(r"moodlemobile://\S+|(?=[0-9b]*[ac-f])[0-9a-f]{32,}", re.IGNORECASE)


def hide_moodle_tokens(text: str) -> str:
    """Remove a Moodle token the student pasted, so it is never sent to the AI (AB#213)."""
    return MOODLE_TOKEN.sub("[הוסר]", text)


UrgencyLevel = Literal["critical", "urgent", "upcoming", "overdue", "no_due"]
ResponseSource = Literal["ai", "fallback", "empty"]
AssistantIntent = Literal["assignments", "schedule", "study", "chat"]


class ChatTurn(BaseModel):
    """Sanitized prior chat turn for multi-turn conversation memory."""

    model_config = ConfigDict(extra="ignore")

    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=1000)

    _hide_tokens = field_validator("text")(hide_moodle_tokens)


class AssignmentInput(BaseModel):
    """Sanitized assignment payload; extra/secret fields are dropped."""

    model_config = ConfigDict(extra="ignore")

    id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=300)
    course_id: int | None = Field(
        default=None,
        validation_alias=AliasChoices("course_id", "courseId"),
    )
    course_name: str | None = Field(
        default=None,
        max_length=200,
        validation_alias=AliasChoices("course_name", "courseName", "course"),
    )
    due: int | None = Field(default=None, ge=0)
    status: str = Field(default="unknown", max_length=32)
    avg_hours: float | None = Field(
        default=None,
        ge=0.0,
        le=500.0,
        validation_alias=AliasChoices("avg_hours", "avgHours"),
    )
    reports_count: int | None = Field(
        default=None,
        ge=0,
        validation_alias=AliasChoices("reports_count", "reportsCount"),
    )


class CourseInput(BaseModel):
    """Minimal course metadata used to resolve assignment course names."""

    model_config = ConfigDict(extra="ignore")

    id: int = Field(gt=0)
    fullname: str = Field(default="", max_length=200)
    shortname: str = Field(default="", max_length=100)


class AssistantRecommendRequest(BaseModel):
    """Incoming recommendation request; unknown fields (e.g. uid/tokens) are stripped."""

    model_config = ConfigDict(extra="ignore")

    question: str = Field(min_length=1, max_length=600)
    assignments: list[AssignmentInput] = Field(default_factory=list, max_length=500)
    courses: list[CourseInput] = Field(default_factory=list, max_length=100)
    hidden_ids: list[int] = Field(
        default_factory=list,
        max_length=5000,
        validation_alias=AliasChoices("hidden_ids", "hiddenIds"),
    )
    max_items: int = Field(
        default=5,
        ge=1,
        le=20,
        validation_alias=AliasChoices("max_items", "maxItems"),
    )
    history: list[ChatTurn] = Field(default_factory=list, max_length=12)

    @field_validator("question")
    @classmethod
    def _strip_non_empty_question(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("יש להזין שאלה לא ריקה")
        return hide_moodle_tokens(cleaned)


class RecommendationItem(BaseModel):
    """Server-authoritative recommendation card returned to the UI."""

    rank: int
    id: int
    name: str
    course: str
    due: int | None
    due_display: str
    urgency: UrgencyLevel
    days_left: int | None
    status: str
    avg_hours: float | None = None
    reports_count: int | None = None
    reason: str


class ScheduleLessonItem(BaseModel):
    """Server-authoritative lesson card returned for schedule/daily-agenda questions (AB#199)."""

    id: str
    course_name: str
    date: str
    date_display: str
    weekday_label: str
    start_time: str
    end_time: str
    room: str | None = None
    room_display: str
    lesson_type: str | None = None


class StudySession(BaseModel):
    """One study session inside a free window (AB#191)."""

    start_time: str
    end_time: str


class StudySlot(BaseModel):
    """The recommended free window and how to split it into sessions (AB#191)."""

    date: str
    date_display: str
    weekday_label: str
    start_time: str
    end_time: str
    minutes: int
    duration_display: str
    sessions: list[StudySession]


class AssistantRecommendResponse(BaseModel):
    """Structured response returned by /api/assistant/recommend (assignments, schedule or study time)."""

    intent: AssistantIntent = "assignments"
    summary: str
    recommendations: list[RecommendationItem] = Field(default_factory=list)
    lessons: list[ScheduleLessonItem] = Field(default_factory=list)
    study: StudySlot | None = None
    schedule_is_empty: bool = False
    source: ResponseSource
    data_version: str
    total_open: int
    schedule_version: str | None = None


@dataclass(frozen=True)
class SafeAssignment:
    """Normalized, secret-free assignment entry ready for ranking."""

    id: int
    name: str
    course: str
    due: int | None
    status: str
    avg_hours: float | None
    reports_count: int | None


@dataclass(frozen=True)
class AssistantContext:
    """Verified, secret-free context scoped strictly to one authenticated user."""

    user_uid: str
    question: str
    assignments: tuple[SafeAssignment, ...]
    total_received: int
    submitted_count: int
    hidden_count: int
    data_version: str


def _clean_course_name(course: CourseInput) -> str:
    """Strip JCT numeric course prefix when present and fall back cleanly."""
    raw = (course.fullname or course.shortname or "").strip()
    if not raw:
        return DEFAULT_COURSE_NAME
    if " - " in raw:
        prefix, rest = raw.split(" - ", 1)
        if any(ch.isdigit() for ch in prefix) and rest.strip():
            return rest.strip()
    return raw


def _normalize_status(status: str) -> str:
    cleaned = (status or "").strip().lower()
    return cleaned if cleaned in ALLOWED_STATUSES else "unknown"


def _compute_data_version(assignments: list[SafeAssignment]) -> str:
    """Deterministic digest of the open assignments so stale data is detectable."""
    canonical = [
        {
            "id": a.id,
            "name": a.name,
            "course": a.course,
            "due": a.due,
            "status": a.status,
            "avg_hours": a.avg_hours,
            "reports_count": a.reports_count,
        }
        for a in sorted(assignments, key=lambda item: item.id)
    ]
    blob = json.dumps(canonical, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()[:16]


def build_assignment_context(
    *,
    user_uid: str,
    request: AssistantRecommendRequest,
) -> AssistantContext:
    """Construct a verified, secret-free context for the authenticated user only."""
    if not user_uid or not user_uid.strip():
        raise ValueError("Authenticated user_uid is required")

    course_map = {c.id: _clean_course_name(c) for c in request.courses}
    hidden_set = set(request.hidden_ids)

    seen_ids: set[int] = set()
    open_assignments: list[SafeAssignment] = []
    submitted_count = 0
    hidden_count = 0

    for item in request.assignments:
        if item.id in seen_ids:
            continue
        seen_ids.add(item.id)

        if item.id in hidden_set:
            hidden_count += 1
            continue

        status = _normalize_status(item.status)
        if status == "submitted":
            submitted_count += 1
            continue

        course_name = (item.course_name or "").strip()
        if not course_name and item.course_id is not None:
            course_name = course_map.get(item.course_id, "")
        if not course_name:
            course_name = DEFAULT_COURSE_NAME

        due_value = item.due if item.due and item.due > 0 else None
        open_assignments.append(
            SafeAssignment(
                id=item.id,
                name=item.name.strip(),
                course=course_name,
                due=due_value,
                status=status,
                avg_hours=item.avg_hours,
                reports_count=item.reports_count,
            )
        )

    return AssistantContext(
        user_uid=user_uid.strip(),
        question=request.question.strip(),
        assignments=tuple(open_assignments),
        total_received=len(seen_ids),
        submitted_count=submitted_count,
        hidden_count=hidden_count,
        data_version=_compute_data_version(open_assignments),
    )


def serialize_ranked_for_ai(items: list[RecommendationItem]) -> list[dict]:
    """Return a minimal, secret-free list of verified ranked items for LLM reasoning."""
    return [
        {
            "id": item.id,
            "rank": item.rank,
            "name": item.name,
            "course": item.course,
            "due_display": item.due_display,
            "urgency": item.urgency,
            "days_left": item.days_left,
            "avg_hours": item.avg_hours,
        }
        for item in items
    ]

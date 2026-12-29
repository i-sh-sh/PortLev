"""Study-time recommendation: the longest free window plus the most urgent assignment (AB#191).

Joins two existing engines: study_windows (AB#190) and rank_assignments (AB#176).
Everything is calculated on the server from the user's own data; no AI is involved.
"""
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from app.assistant_context import (
    AssistantContext,
    AssistantRecommendResponse,
    RecommendationItem,
    StudySession,
    StudySlot,
)
from app.assistant_ranking import rank_assignments
from app.assistant_schedule import (
    HEBREW_WEEKDAYS,
    ScheduleQueryError,
    expand_schedule_snapshot,
    israel_tz,
)
from app.schedule_store import ScheduleSnapshot
from app.study_windows import study_windows

SESSION_MINUTES = 180  # longest study session without a break
BREAK_MINUTES = 10
SESSIONS_PER_DAY = 2
MIN_MINUTES = 30  # shorter free time is not worth recommending


@dataclass(frozen=True)
class StudyQuery:
    start_date: date
    end_date: date
    label: str


def detect_study_query(question: str, *, now: datetime | None = None) -> StudyQuery | None:
    """Return the dates the student asked about, or None if this is not a study-time question."""
    asks_when_to_study = "ללמוד" in question and ("מתי" in question or "זמן" in question)
    asks_for_free_time = "פנוי" in question or "חלון" in question
    asks_for_a_room = "חדר" in question or "כיתה" in question
    if asks_for_a_room or not (asks_when_to_study or asks_for_free_time):
        return None

    today = _israel_now(now).date()
    sunday = today - timedelta(days=(today.weekday() + 1) % 7)
    if "שבוע הבא" in question:
        return StudyQuery(sunday + timedelta(days=7), sunday + timedelta(days=13), "בשבוע הבא")
    if "מחרתיים" in question:
        return StudyQuery(today + timedelta(days=2), today + timedelta(days=2), "מחרתיים")
    if "מחר" in question:
        return StudyQuery(today + timedelta(days=1), today + timedelta(days=1), "מחר")
    if "היום" in question:
        return StudyQuery(today, today, "היום")
    for weekday, name in HEBREW_WEEKDAYS.items():
        if name in question:
            day = today + timedelta(days=(weekday - today.weekday()) % 7)
            return StudyQuery(day, day, f"ב{name}")
    return StudyQuery(today, sunday + timedelta(days=6), "השבוע")


def recommend_study_time(
    query: StudyQuery,
    context: AssistantContext,
    *,
    read_snapshot: Callable[[str, str], ScheduleSnapshot],
    now: datetime | None = None,
) -> AssistantRecommendResponse:
    """Recommend when to study and which assignment to work on."""
    try:
        snapshot = read_snapshot(query.start_date.isoformat(), query.end_date.isoformat())
    except Exception as exc:
        raise ScheduleQueryError("לא ניתן לטעון את מערכת השעות כרגע. נסו שוב.") from exc

    current = _israel_now(now)
    windows = _free_windows(snapshot, query, current)
    assignment, due = _most_urgent(context, query, current)

    # Prefer time before the deadline; without any, still show the longest free time.
    in_time = _until(windows, due) if due else windows
    window = _longest(in_time) or _longest(windows)

    return AssistantRecommendResponse(
        intent="study",
        summary=_summary(query, window, assignment, misses_deadline=bool(windows and not in_time)),
        recommendations=[assignment] if assignment else [],
        study=_slot(window) if window else None,
        schedule_is_empty=not snapshot.lessons,
        source="fallback" if window or assignment else "empty",
        data_version=context.data_version,
        total_open=len(context.assignments),
        schedule_version=snapshot.schedule_version,
    )


def _free_windows(snapshot, query: StudyQuery, current: datetime) -> list[tuple[datetime, datetime]]:
    """Free windows that have not passed yet, as (start, end) in Israel time."""
    lessons = expand_schedule_snapshot(snapshot, query.start_date, query.end_date)
    windows = []
    for window in study_windows([lesson.model_dump() for lesson in lessons], query.start_date, query.end_date):
        day = date.fromisoformat(window.date)
        start = max(datetime.combine(day, time.fromisoformat(window.start_time)), _round_up(current))
        windows.append((start, datetime.combine(day, time.fromisoformat(window.end_time))))
    return _long_enough(windows)


def _most_urgent(
    context: AssistantContext, query: StudyQuery, current: datetime
) -> tuple[RecommendationItem | None, datetime | None]:
    """The first assignment in the ranking, and its deadline if it has not passed."""
    opens = max(datetime.combine(query.start_date, time()), current)
    relevant = []
    for item in context.assignments:
        due = _deadline(item.due)
        # Asking about next week: skip what is due before next week starts.
        if due is None or due <= current or due > opens:
            relevant.append(item)
    ranked = rank_assignments(relevant, now=current.replace(tzinfo=israel_tz()), max_items=1)
    if not ranked:
        return None, None
    due = _deadline(ranked[0].due)
    return ranked[0], due if due and due > current else None


def _until(windows, due: datetime) -> list[tuple[datetime, datetime]]:
    return _long_enough([(start, min(end, due)) for start, end in windows])


def _long_enough(windows) -> list[tuple[datetime, datetime]]:
    return [(start, end) for start, end in windows if end - start >= timedelta(minutes=MIN_MINUTES)]


def _longest(windows) -> tuple[datetime, datetime] | None:
    """Windows are in time order and max keeps the first, so a tie goes to the earlier one."""
    return max(windows, key=lambda window: window[1] - window[0], default=None)


def _slot(window: tuple[datetime, datetime]) -> StudySlot:
    start, end = window
    minutes = int((end - start).total_seconds() // 60)
    return StudySlot(
        date=start.date().isoformat(),
        date_display=start.strftime("%d.%m.%Y"),
        weekday_label=HEBREW_WEEKDAYS[start.weekday()],
        start_time=start.strftime("%H:%M"),
        end_time=end.strftime("%H:%M"),
        minutes=minutes,
        duration_display=_duration(minutes),
        sessions=_sessions(start, end),
    )


def _sessions(start: datetime, end: datetime) -> list[StudySession]:
    """Split a long window: up to two sessions of up to three hours, with a break between them."""
    sessions = []
    while len(sessions) < SESSIONS_PER_DAY and end - start >= timedelta(minutes=MIN_MINUTES):
        stop = min(end, start + timedelta(minutes=SESSION_MINUTES))
        sessions.append(StudySession(start_time=start.strftime("%H:%M"), end_time=stop.strftime("%H:%M")))
        start = stop + timedelta(minutes=BREAK_MINUTES)
    return sessions


def _summary(query: StudyQuery, window, assignment, *, misses_deadline: bool) -> str:
    if window is None:
        text = f"לא נשאר לך זמן פנוי ללימוד {query.label}."
        if assignment:
            text += f" המטלה הדחופה ביותר היא {assignment.name} ({assignment.course})."
        return text

    start, end = window
    free = (
        f"{HEBREW_WEEKDAYS[start.weekday()]}, מ־{start:%H:%M} עד {end:%H:%M} "
        f"({_duration(int((end - start).total_seconds() // 60))})"
    )
    if misses_deadline:
        return (
            f"לא נשאר זמן פנוי לפני ההגשה של {assignment.name} ({assignment.course}). "
            f"הזמן הפנוי הארוך ביותר {query.label}: {free}."
        )
    text = f"הזמן הפנוי הארוך ביותר {query.label}: {free}."
    if assignment:
        return f"{text} כדאי לעבוד בו על {assignment.name} ({assignment.course})."
    return f"{text} אין כרגע מטלות פתוחות לשבץ בו."


def _duration(minutes: int) -> str:
    hours, rest = divmod(minutes, 60)
    if not hours:
        return f"{rest} דקות"
    text = {1: "שעה", 2: "שעתיים"}.get(hours, f"{hours} שעות")
    return f"{text} ו־{rest} דקות" if rest else text


def _israel_now(now: datetime | None) -> datetime:
    """Israel wall-clock time without tzinfo, to compare with schedule hours."""
    return (now or datetime.now(tz=israel_tz())).astimezone(israel_tz()).replace(tzinfo=None)


def _deadline(due: int | None) -> datetime | None:
    return datetime.fromtimestamp(due, tz=israel_tz()).replace(tzinfo=None) if due else None


def _round_up(moment: datetime) -> datetime:
    """Next multiple of five minutes, so a window does not start at 16:07."""
    floor = moment.replace(minute=moment.minute // 5 * 5, second=0, microsecond=0)
    return floor if floor == moment else floor + timedelta(minutes=5)

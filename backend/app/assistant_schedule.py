"""Schedule & daily-agenda intent routing and server-side query adapter (AB#198, AB#199).

Routes questions about today's classes, weekly schedule, or room/building
locations directly to the authenticated user's personal schedule in Firestore
(`ScheduleStore`), normalized to `Asia/Jerusalem` time. Works independently of
Moodle assignments (even when the student has no open assignments).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import re
from typing import Callable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.assistant_context import AssistantRecommendResponse, ScheduleLessonItem
from app.schedule_store import ScheduleSnapshot

UNKNOWN_ROOM_LABEL = "מיקום לא ידוע"

# Python date.weekday(): Mon=0..Sun=6. Map to Hebrew day names.
HEBREW_WEEKDAYS = {
    6: "יום ראשון",
    0: "יום שני",
    1: "יום שלישי",
    2: "יום רביעי",
    3: "יום חמישי",
    4: "יום שישי",
    5: "שבת",
}

# Patterns matching Hebrew weekday references -> Python date.weekday()
_WEEKDAY_PATTERNS: tuple[tuple[re.Pattern[str], int], ...] = (
    (re.compile(r"(?:^|\s)ב?(?:יום\s+)?ראשון(?:\s|[?!.,]|$)"), 6),
    (re.compile(r"(?:^|\s)ב?(?:יום\s+)?שני(?:\s|[?!.,]|$)"), 0),
    (re.compile(r"(?:^|\s)ב?(?:יום\s+)?שלישי(?:\s|[?!.,]|$)"), 1),
    (re.compile(r"(?:^|\s)ב?(?:יום\s+)?רביעי(?:\s|[?!.,]|$)"), 2),
    (re.compile(r"(?:^|\s)ב?(?:יום\s+)?חמישי(?:\s|[?!.,]|$)"), 3),
    (re.compile(r"(?:^|\s)ב?(?:יום\s+)?שישי(?:\s|[?!.,]|$)"), 4),
    (re.compile(r"(?:^|\s)ב?(?:יום\s+)?שבת(?:\s|[?!.,]|$)"), 5),
)

_SCHEDULE_KEYWORDS = (
    "שיעור",
    "שיעורים",
    "מערכת",
    "סדר יום",
    "סדר היום",
    "לו\"ז",
    "לו״ז",
    "לוז",
    "חדר",
    "בניין",
    "כיתה",
    "הרצאה",
    "הרצאות",
    "מיקום",
)

_ASSIGNMENT_PRIORITY_KEYWORDS = (
    "מטלה",
    "מטלות",
    "הגשה",
    "הגשות",
    "תרגיל בית",
    "דדליין",
    "להתמקד",
    "עדיפות",
    "עדיפויות",
    "דחוף",
    "דחופות",
)

_COURSE_STOPWORDS = frozenset({
    "איפה", "היכן", "מתי", "אילו", "איזה", "מה", "יש", "לי", "שלי", "של", "את", "על",
    "באיזה", "באיזו", "חדר", "בניין", "כיתה", "מיקום", "מתקיים", "מתקיימת", "מתחיל",
    "השיעור", "שיעור", "שיעורים", "הרצאה", "תרגול", "במערכת", "מערכת", "השעות", "שעות",
    "סדר", "היום", "יום", "מחר", "מחרתיים", "השבוע", "הבא", "בשבוע", "הקרוב",
    "ראשון", "שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת",
    "ביום", "לגבי", "האם", "בבקשה", "כרגע", "עכשיו",
})


class ScheduleQueryError(Exception):
    """Raised when the user's schedule cannot be loaded from storage."""


@dataclass(frozen=True)
class ScheduleQuery:
    """Parsed schedule intent with Israel-normalized inclusive date range."""

    start_date: date
    end_date: date
    scope_label: str
    is_single_day: bool
    is_location_question: bool
    course_terms: tuple[str, ...] = ()


def israel_tz():
    """Return Asia/Jerusalem ZoneInfo, falling back to UTC+2 when tzdata is absent."""
    try:
        return ZoneInfo("Asia/Jerusalem")
    except ZoneInfoNotFoundError:
        return timezone(timedelta(hours=2))


def israel_today(now: datetime | None = None) -> date:
    """Compute today's calendar date in Asia/Jerusalem (handles midnight rollover)."""
    tz = israel_tz()
    if now is None:
        return datetime.now(tz=tz).date()
    localized = now.astimezone(tz) if now.tzinfo else now.replace(tzinfo=tz)
    return localized.date()


def _clean_course_title(raw_name: str) -> str:
    """Strip JCT numeric prefix (e.g. '151111.2.5787 - מערכות הפעלה') when present."""
    cleaned = (raw_name or "").strip()
    if " - " in cleaned:
        prefix, rest = cleaned.split(" - ", 1)
        if any(ch.isdigit() for ch in prefix) and rest.strip():
            return rest.strip()
    return cleaned


def _extract_course_terms(question: str) -> tuple[str, ...]:
    """Extract meaningful tokens that may identify a specific course name."""
    cleaned = re.sub(r"[?!.,:;()\"'״׳\-–—]", " ", question)
    tokens: list[str] = []
    for raw in cleaned.split():
        token = raw.strip()
        if len(token) < 2:
            continue
        if token in _COURSE_STOPWORDS:
            continue
        # Strip common Hebrew single-letter prefix (ב/ל/ה/מ) only when checking stopwords.
        if len(token) > 2 and token[0] in ("ב", "ל", "ה", "מ") and token[1:] in _COURSE_STOPWORDS:
            continue
        tokens.append(token.lower())
    return tuple(dict.fromkeys(tokens))


def detect_schedule_query(question: str, *, now: datetime | None = None) -> ScheduleQuery | None:
    """Return a ScheduleQuery if the question asks about schedule/classes, else None."""
    text = (question or "").strip()
    if not text:
        return None

    has_schedule_kw = any(kw in text for kw in _SCHEDULE_KEYWORDS)
    has_assignment_kw = any(kw in text for kw in _ASSIGNMENT_PRIORITY_KEYWORDS)

    # Assignment-focused questions must stay on the assignment prioritization path.
    if not has_schedule_kw or (has_assignment_kw and "שיעור" not in text and "מערכת" not in text and "חדר" not in text and "בניין" not in text):
        return None

    today = israel_today(now)
    sunday = today - timedelta(days=(today.weekday() + 1) % 7)
    is_location = any(kw in text for kw in ("חדר", "בניין", "כיתה", "איפה", "היכן", "מיקום"))
    course_terms = _extract_course_terms(text)

    if "מחרתיים" in text:
        target = today + timedelta(days=2)
        return ScheduleQuery(target, target, "מחרתיים", True, is_location, course_terms)

    if "מחר" in text:
        target = today + timedelta(days=1)
        return ScheduleQuery(target, target, "מחר", True, is_location, course_terms)

    if "היום" in text or "סדר יום" in text or "סדר היום" in text:
        return ScheduleQuery(today, today, "היום", True, is_location, course_terms)

    for pattern, py_weekday in _WEEKDAY_PATTERNS:
        if pattern.search(text):
            delta = (py_weekday - today.weekday()) % 7
            target = today + timedelta(days=delta)
            return ScheduleQuery(target, target, HEBREW_WEEKDAYS[py_weekday], True, is_location, course_terms)

    if "השבוע הבא" in text or "בשבוע הבא" in text:
        next_sunday = sunday + timedelta(days=7)
        return ScheduleQuery(next_sunday, next_sunday + timedelta(days=6), "השבוע הבא", False, is_location, course_terms)

    if "השבוע" in text or is_location or course_terms:
        return ScheduleQuery(sunday, sunday + timedelta(days=6), "השבוע", False, is_location, course_terms)

    return ScheduleQuery(today, today, "היום", True, is_location, course_terms)


def expand_schedule_snapshot(
    snapshot: ScheduleSnapshot,
    start_date: date,
    end_date: date,
) -> list[ScheduleLessonItem]:
    """Expand stored definitions and apply exceptions over [start_date, end_date] inclusively."""
    if start_date > end_date:
        raise ValueError("Invalid date range")

    exceptions = {(exc.lesson_id, exc.date): exc for exc in snapshot.exceptions}
    items: list[ScheduleLessonItem] = []

    for stored in snapshot.lessons:
        if stored.is_deleted:
            continue
        lesson = stored.lesson
        first = date.fromisoformat(lesson.first_date)
        until = date.fromisoformat(lesson.until_date)
        range_start = max(start_date, first)
        range_end = min(end_date, until)
        if range_start > range_end:
            continue

        if lesson.recurrence == "once":
            occ_dates = [first] if range_start <= first <= range_end else []
        else:
            offset = (first.weekday() - range_start.weekday()) % 7
            cur = range_start + timedelta(days=offset)
            occ_dates = []
            while cur <= range_end:
                occ_dates.append(cur)
                cur += timedelta(days=7)

        for occ in occ_dates:
            occ_iso = occ.isoformat()
            effective = lesson
            exc = exceptions.get((stored.id, occ_iso))
            if exc:
                if exc.is_cancelled:
                    continue
                effective = exc.apply_to(lesson)

            room = effective.room
            items.append(
                ScheduleLessonItem(
                    id=stored.id,
                    course_name=_clean_course_title(effective.course_name),
                    date=occ_iso,
                    date_display=occ.strftime("%d.%m.%Y"),
                    weekday_label=HEBREW_WEEKDAYS[occ.weekday()],
                    start_time=effective.start_time,
                    end_time=effective.end_time,
                    room=room,
                    room_display=room if room else UNKNOWN_ROOM_LABEL,
                    lesson_type=effective.lesson_type,
                )
            )

    items.sort(key=lambda item: (item.date, item.start_time, item.end_time, item.id))
    return items


def _filter_by_course_terms(
    lessons: list[ScheduleLessonItem],
    course_terms: tuple[str, ...],
) -> list[ScheduleLessonItem]:
    """Filter lessons to those matching course query terms when a course was mentioned."""
    if not course_terms:
        return lessons

    matched: list[ScheduleLessonItem] = []
    for item in lessons:
        haystack = item.course_name.lower()
        if any(term in haystack for term in course_terms):
            matched.append(item)
    return matched


def answer_schedule_question(
    query: ScheduleQuery,
    *,
    read_snapshot: Callable[[str, str], ScheduleSnapshot],
) -> AssistantRecommendResponse:
    """Build a focused Hebrew schedule response from the user's verified ScheduleStore snapshot."""
    try:
        snapshot = read_snapshot(query.start_date.isoformat(), query.end_date.isoformat())
    except Exception as exc:
        raise ScheduleQueryError("לא ניתן לטעון את מערכת השעות כרגע. נסו שוב.") from exc

    lessons = expand_schedule_snapshot(snapshot, query.start_date, query.end_date)
    filtered = _filter_by_course_terms(lessons, query.course_terms) if query.course_terms else lessons

    # If the user asked for a specific day AND no course terms matched anything,
    # distinguish between an explicit course filter vs general phrasing.
    if query.course_terms and not filtered and not query.is_location_question and query.is_single_day:
        # e.g., "איזה שיעורים יש לי היום במכללה?" -> keep day's lessons when no course name matched.
        filtered = lessons

    if not filtered:
        if query.course_terms and lessons:
            summary = f"לא נמצאו שיעורים תואמים במערכת שלך עבור {query.scope_label}."
        elif query.is_single_day:
            day_str = f"{HEBREW_WEEKDAYS[query.start_date.weekday()]}, {query.start_date.strftime('%d.%m.%Y')}"
            summary = f"אין לך שיעורים מתוכננים ל{query.scope_label} ({day_str})."
        else:
            summary = f"אין לך שיעורים מתוכננים עבור {query.scope_label}."
        return AssistantRecommendResponse(
            intent="schedule",
            summary=summary,
            recommendations=[],
            lessons=[],
            source="empty",
            data_version=f"schedule:{snapshot.schedule_version}",
            total_open=0,
            schedule_version=snapshot.schedule_version,
        )

    count = len(filtered)
    if query.is_single_day:
        day_str = f"{HEBREW_WEEKDAYS[query.start_date.weekday()]}, {query.start_date.strftime('%d.%m.%Y')}"
        if count == 1:
            only = filtered[0]
            summary = (
                f"ל{query.scope_label} ({day_str}) יש לך שיעור אחד: "
                f"{only.course_name} ({only.start_time}–{only.end_time}, {only.room_display})."
            )
        else:
            summary = f"ל{query.scope_label} ({day_str}) יש לך {count} שיעורים במערכת:"
    else:
        if count == 1:
            only = filtered[0]
            summary = (
                f"מצאתי שיעור אחד ב{query.scope_label}: "
                f"{only.course_name} ב{only.weekday_label} ({only.date_display}), "
                f"{only.start_time}–{only.end_time}, {only.room_display}."
            )
        else:
            summary = f"מצאתי {count} שיעורים ב{query.scope_label} לפי סדר כרונולוגי:"

    return AssistantRecommendResponse(
        intent="schedule",
        summary=summary,
        recommendations=[],
        lessons=filtered,
        source="fallback",
        data_version=f"schedule:{snapshot.schedule_version}",
        total_open=0,
        schedule_version=snapshot.schedule_version,
    )

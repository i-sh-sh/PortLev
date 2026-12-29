"""Validated lesson definitions shared by the schedule storage and API layers."""

import re
from dataclasses import asdict, dataclass, field, replace
from datetime import date
from typing import Literal


def _parse_date(value: str) -> date:
    """Accept only real calendar dates in YYYY-MM-DD format."""
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("התאריך חייב להיות בפורמט YYYY-MM-DD")
    return date.fromisoformat(value)


def _validate_time(value: str) -> None:
    """Accept only 24-hour times in HH:mm format."""
    if not isinstance(value, str) or not re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]", value):
        raise ValueError("השעה חייבת להיות בפורמט HH:mm")


@dataclass
class LessonDefinition:
    """One lesson series or a single lesson, before any occurrence overrides."""

    course_name: str
    start_time: str
    end_time: str
    recurrence: Literal["once", "weekly"]
    first_date: str
    until_date: str
    room: str | None = None
    color: str | None = None
    course_id: int | None = None
    lesson_type: Literal["lecture", "practice"] | None = None

    def __post_init__(self) -> None:
        """Normalize optional fields and validate the complete lesson on creation."""
        if not isinstance(self.course_name, str) or not 1 <= len(self.course_name.strip()) <= 500:
            raise ValueError("שם הקורס חייב להכיל בין 1 ל-500 תווים")
        self.course_name = self.course_name.strip()

        _validate_time(self.start_time)
        _validate_time(self.end_time)
        if self.start_time >= self.end_time:
            raise ValueError("שעת הסיום חייבת להיות מאוחרת משעת ההתחלה")

        first = _parse_date(self.first_date)
        until = _parse_date(self.until_date)
        if self.recurrence not in ("once", "weekly"):
            raise ValueError("סוג החזרה חייב להיות once או weekly")
        if until < first or (self.recurrence == "once" and until != first):
            raise ValueError("טווח התאריכים אינו מתאים לסוג החזרה")

        if self.course_id is not None and (type(self.course_id) is not int or self.course_id <= 0):
            raise ValueError("מזהה קורס לא תקין")
        if self.lesson_type not in (None, "lecture", "practice"):
            raise ValueError("סוג שיעור לא תקין")

        if self.room is not None:
            if not isinstance(self.room, str):
                raise ValueError("החדר חייב להיות מחרוזת או null")
            self.room = self.room.strip() or None

        if self.color is not None:
            if not isinstance(self.color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", self.color):
                raise ValueError("הצבע חייב להיות בפורמט #RRGGBB")
            self.color = self.color.upper()

    def to_dict(self) -> dict:
        """Return the lesson fields as a Firestore-compatible dictionary."""
        fields = asdict(self)
        # Keep older lesson records compatible with the existing schedule consumers.
        if self.course_id is None:
            fields.pop("course_id")
        if self.lesson_type is None:
            fields.pop("lesson_type")
        return fields


@dataclass
class OccurrenceException:
    """Changes or cancellation of one occurrence of a weekly lesson."""

    lesson_id: str
    date: str
    changes: dict[str, str | None] = field(default_factory=dict)
    is_cancelled: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.lesson_id, str) or not self.lesson_id or "/" in self.lesson_id:
            raise ValueError("Invalid lesson ID")
        _parse_date(self.date)
        if type(self.is_cancelled) is not bool:
            raise ValueError("Invalid cancellation flag")
        if not isinstance(self.changes, dict) or self.changes.keys() - {
            "course_name", "start_time", "end_time", "room"
        }:
            raise ValueError("Invalid occurrence changes")
        if not self.changes and not self.is_cancelled:
            raise ValueError("An exception must change or cancel an occurrence")
        self.changes = self.changes.copy()

    def apply_to(self, lesson: LessonDefinition) -> LessonDefinition:
        """Validate the occurrence date and combine its changes with the series."""
        occurrence = _parse_date(self.date)
        first = _parse_date(lesson.first_date)
        until = _parse_date(lesson.until_date)
        if lesson.recurrence != "weekly" or not first <= occurrence <= until or (occurrence - first).days % 7:
            raise ValueError("Date is not an occurrence of the weekly series")
        # replace creates a new definition and runs LessonDefinition validation.
        return replace(lesson, **self.changes)

    def to_dict(self) -> dict:
        """Return only the exception fields, not a copy of the lesson."""
        return asdict(self)

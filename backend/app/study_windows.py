"""Free study windows between a student's lessons (AB#190).

A pure calculation: no database, network or clock. Lessons use the shape of
docs/schedule-api.md: a list of dicts, one for each occurrence, with date and hours.
"""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, time, timedelta


PREPARATION_MINUTES = 15  # after every lesson
DAY_START = 8 * 60
DAY_END = 22 * 60 + 30  # some lessons end late in the evening
FRIDAY_END = 13 * 60
FRIDAY, SATURDAY = 4, 5  # date.weekday()


@dataclass(frozen=True)
class StudyWindow:
    date: str  # YYYY-MM-DD
    start_time: str  # HH:mm
    end_time: str  # HH:mm
    minutes: int


def study_windows(lessons: list[dict], start_date: date, end_date: date) -> list[StudyWindow]:
    """Return the free windows of each day in the range (inclusive), in time order."""
    busy = _busy_by_day(lessons)
    windows = []
    day = start_date
    while day <= end_date:
        hours = _study_hours(day)
        if hours:
            windows += [
                StudyWindow(day.isoformat(), _clock(start), _clock(end), end - start)
                for start, end in _gaps(busy[day], *hours)
            ]
        day += timedelta(days=1)
    return windows


def _study_hours(day: date) -> tuple[int, int] | None:
    """Without this, an always empty Saturday would be the longest window every week."""
    if day.weekday() == SATURDAY:
        return None
    return DAY_START, FRIDAY_END if day.weekday() == FRIDAY else DAY_END


def _busy_by_day(lessons: list[dict]) -> dict[date, list[tuple[int, int]]]:
    """Group the lessons by date, each one followed by its preparation time."""
    busy = defaultdict(list)
    for lesson in lessons:
        start, end = _minutes(lesson["start_time"]), _minutes(lesson["end_time"])
        if end <= start:
            raise ValueError("lesson must end after it starts")
        busy[date.fromisoformat(lesson["date"])].append((start, end + PREPARATION_MINUTES))
    return busy


def _gaps(busy: list[tuple[int, int]], opens: int, closes: int) -> list[tuple[int, int]]:
    """Walk over the day; free_from is the end of everything busy so far."""
    gaps = []
    free_from = opens
    for start, end in sorted(busy):
        if min(start, closes) > free_from:
            gaps.append((free_from, min(start, closes)))
        free_from = max(free_from, end)  # joins overlapping and adjacent lessons
    if closes > free_from:
        gaps.append((free_from, closes))
    return gaps


def _minutes(clock: str) -> int:
    parsed = time.fromisoformat(clock)
    return parsed.hour * 60 + parsed.minute


def _clock(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"

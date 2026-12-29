"""Pure conflict calculations for concrete occurrences and recurring definitions."""
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import date, timedelta

from app.schedule_models import OccurrenceException
from app.schedule_store import StoredLesson


@dataclass(frozen=True)
class LessonOccurrence:
    id: str
    course_name: str
    date: str
    start_time: str
    end_time: str
    room: str | None = None
    color: str | None = None

    def to_dict(self):
        return asdict(self)


def _overlap(a, b):
    return a.start_time < b.end_time and b.start_time < a.end_time


def check_schedule_conflicts(
    proposed_lessons: list[LessonOccurrence],
    existing_lessons: list[LessonOccurrence],
    excluded_occurrences: set[tuple[str, date]] | None = None,
) -> list[LessonOccurrence]:
    """Return conflicting occurrences once, allowing adjacent lessons and self edits."""
    excluded = excluded_occurrences or set()
    existing_by_date = defaultdict(list)
    for lesson in existing_lessons:
        if (lesson.id, date.fromisoformat(lesson.date)) not in excluded:
            existing_by_date[lesson.date].append(lesson)
    proposed_by_date = defaultdict(list)
    conflicts = {}
    for proposed in proposed_lessons:
        for existing in existing_by_date[proposed.date]:
            if _overlap(proposed, existing):
                conflicts[(existing.id, existing.date)] = existing
        for other in proposed_by_date[proposed.date]:
            if _overlap(proposed, other):
                conflicts[(other.id, other.date)] = other
                conflicts[(proposed.id, proposed.date)] = proposed
        proposed_by_date[proposed.date].append(proposed)
    return sorted(conflicts.values(), key=lambda lesson: (lesson.date, lesson.start_time, lesson.id))


def _occurs(lesson, day):
    first = date.fromisoformat(lesson.first_date)
    if not first <= day <= date.fromisoformat(lesson.until_date):
        return False
    return day == first if lesson.recurrence == 'once' else day.weekday() == first.weekday()


def _occurrence(stored, day, exceptions):
    lesson = stored.lesson
    exception = exceptions.get((stored.id, day.isoformat()))
    if exception:
        if exception.is_cancelled:
            return None
        lesson = exception.apply_to(lesson)
    return LessonOccurrence(stored.id, lesson.course_name, day.isoformat(),
                            lesson.start_time, lesson.end_time, lesson.room, lesson.color)


def definition_conflicts(proposed: StoredLesson, existing: list[StoredLesson], exceptions: list[OccurrenceException]):
    """Check every distinct overlap pattern without expanding years of weekly lessons.

    Regular occurrences repeat the same times, so one unaffected date is enough.
    Every exceptional date is checked separately, including moved/cancelled lessons.
    """
    overrides = {(e.lesson_id, e.date): e for e in exceptions}
    conflicts = {}
    for stored in existing:
        if stored.is_deleted or stored.id == proposed.id:
            continue
        first = max(date.fromisoformat(proposed.lesson.first_date), date.fromisoformat(stored.lesson.first_date))
        last = min(date.fromisoformat(proposed.lesson.until_date), date.fromisoformat(stored.lesson.until_date))
        if first > last:
            continue
        special = {date.fromisoformat(e.date) for e in exceptions
                   if e.lesson_id in (proposed.id, stored.id) and first.isoformat() <= e.date <= last.isoformat()}
        candidates = set(special)
        if proposed.lesson.recurrence == 'once':
            candidates.add(date.fromisoformat(proposed.lesson.first_date))
        elif stored.lesson.recurrence == 'once':
            candidates.add(date.fromisoformat(stored.lesson.first_date))
        else:
            offset = (date.fromisoformat(proposed.lesson.first_date).weekday() - first.weekday()) % 7
            # Ordinals avoid overflowing date.max when a series runs through year 9999.
            ordinal = first.toordinal() + offset
            while ordinal <= last.toordinal() and date.fromordinal(ordinal) in special:
                ordinal += 7
            if ordinal <= last.toordinal():
                candidates.add(date.fromordinal(ordinal))
        for day in sorted(candidates):
            if not _occurs(proposed.lesson, day) or not _occurs(stored.lesson, day):
                continue
            incoming = _occurrence(proposed, day, overrides)
            current = _occurrence(stored, day, overrides)
            if incoming and current:
                for conflict in check_schedule_conflicts([incoming], [current]):
                    # Report each conflicting series once, at its first conflicting date.
                    conflicts.setdefault(conflict.id, conflict)
    return sorted(conflicts.values(), key=lambda lesson: (lesson.date, lesson.start_time, lesson.id))

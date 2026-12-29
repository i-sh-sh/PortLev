"""Shared read-only schedule retrieval for the calendar and assistant (AB#151)."""

from dataclasses import dataclass
from datetime import date

from app import config
from app.firebase import get_db
from app.schedule_store import ScheduleSnapshot, ScheduleStore


class ScheduleUnavailableError(Exception):
    """The schedule could not be loaded; this must never become an empty result."""


@dataclass(frozen=True)
class ScheduleResult:
    start_date: date
    end_date: date
    schedule_version: str
    lessons: list[dict]

    def to_dict(self) -> dict:
        """Return ISO dates and the existing public lesson shape, without store records."""
        return {
            'start_date': self.start_date.isoformat(),
            'end_date': self.end_date.isoformat(),
            'schedule_version': self.schedule_version,
            'lessons': self.lessons,
        }


def _validate_range(start_date: date, end_date: date) -> None:
    # datetime subclasses date but is not a calendar date accepted by this API.
    if type(start_date) is not date or type(end_date) is not date:
        raise ValueError('יש להעביר תאריכים כאובייקטי date.')
    if start_date > end_date:
        raise ValueError('תאריך הסיום קודם לתאריך ההתחלה.')
    if (end_date - start_date).days + 1 > config.SCHEDULE_MAX_RANGE_DAYS:
        raise ValueError('טווח השליפה ארוך מהמותר.')


def expand_schedule_snapshot(
    snapshot: ScheduleSnapshot, start_date: date, end_date: date,
) -> ScheduleResult:
    """Expand only requested occurrences, retaining the version from the same snapshot."""
    _validate_range(start_date, end_date)
    overrides = {(item.lesson_id, item.date): item for item in snapshot.exceptions}
    lessons = []
    for stored in snapshot.lessons:
        if stored.is_deleted:
            continue
        base = stored.lesson
        first = date.fromisoformat(base.first_date)
        lower = max(start_date, first).toordinal()
        upper = min(end_date, date.fromisoformat(base.until_date)).toordinal()
        if lower > upper:
            continue
        if base.recurrence == 'once':
            days = [first.toordinal()] if lower <= first.toordinal() <= upper else []
        else:
            # Jump directly to the first occurrence in range. Ordinals avoid
            # overflowing date.max for the UI's series ending at 9999-12-31.
            lower += (first.toordinal() - lower) % 7
            days = range(lower, upper + 1, 7)
        for ordinal in days:
            day = date.fromordinal(ordinal).isoformat()
            exception = overrides.get((stored.id, day))
            if exception and exception.is_cancelled:
                continue
            effective = exception.apply_to(base) if exception else base
            # Preserve the weekly API fields used by the editor and lesson cards.
            # Build from the validated definition, never from raw Firestore data.
            lessons.append({
                'id': stored.id,
                'date': day,
                'series_values': {key: getattr(base, key) for key in (
                    'course_name', 'start_time', 'end_time', 'room')},
                **effective.to_dict(),
            })
    lessons.sort(key=lambda item: (item['date'], item['start_time'], item['end_time'], item['id']))
    return ScheduleResult(start_date, end_date, snapshot.schedule_version, lessons)


def get_user_schedule(
    user_id: str, start_date: date, end_date: date, *, db=None,
) -> ScheduleResult:
    """Read a verified user's schedule. Only server code may supply the UID.

    Invalid inputs fail before database access. No cache or writes are performed;
    definitions, exceptions and version come from one read-only snapshot.
    The optional db lets server callers share their existing Firestore client.
    """
    if not isinstance(user_id, str) or not user_id.strip() or '/' in user_id:
        raise ValueError('נדרש מזהה משתמש מאומת.')
    _validate_range(start_date, end_date)
    try:
        store = ScheduleStore(get_db() if db is None else db, user_id)
        snapshot = store.read_snapshot(start_date.isoformat(), end_date.isoformat())
        return expand_schedule_snapshot(snapshot, start_date, end_date)
    except Exception as exc:
        raise ScheduleUnavailableError('לא ניתן לטעון את מערכת השעות כרגע. נסו שוב.') from exc

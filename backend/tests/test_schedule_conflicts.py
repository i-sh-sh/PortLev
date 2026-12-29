"""Conflict rules: adjacent slots, self edits, recurrence and occurrence exceptions."""
from datetime import date
from app.schedule_conflicts import LessonOccurrence, check_schedule_conflicts, definition_conflicts
from app.schedule_models import LessonDefinition, OccurrenceException
from app.schedule_store import StoredLesson


def occurrence(id, start='10:00', end='12:00', day='2027-01-03'):
    return LessonOccurrence(id, f'Course {id}', day, start, end)


def series(id, start='10:00', end='12:00', first='2027-01-03', until='9999-12-31', recurrence='weekly'):
    return StoredLesson(id, LessonDefinition(f'Course {id}', start, end, recurrence, first, until))


def test_adjacent_different_dates_self_edits_and_duplicates():
    proposed = occurrence('new')
    assert check_schedule_conflicts([proposed], [occurrence('old', '12:00', '13:00')]) == []
    assert check_schedule_conflicts([proposed], [occurrence('old', day='2027-01-04')]) == []
    existing = occurrence('old')
    assert check_schedule_conflicts([proposed], [existing, existing]) == [existing]
    assert check_schedule_conflicts([proposed], [existing], {('old', date(2027, 1, 3))}) == []


def test_overlaps_include_enclosing_and_partial_intervals():
    for start, end in [('09:00', '13:00'), ('11:00', '13:00'), ('09:00', '11:00'), ('10:00', '12:00')]:
        existing = occurrence('old', start, end)
        assert check_schedule_conflicts([occurrence('new')], [existing]) == [existing]


def test_conflicts_inside_proposed_batch_return_both():
    a, b = occurrence('a'), occurrence('b', '11:00', '13:00')
    assert check_schedule_conflicts([a, b], []) == [a, b]


def test_recurring_series_find_first_conflict_without_expanding_all_years():
    result = definition_conflicts(series('new'), [series('old')], [])
    assert len(result) == 1 and result[0].date == '2027-01-03'
    assert definition_conflicts(series('new'), [series('old', first='2027-01-04')], []) == []
    assert definition_conflicts(series('new', first='2027-02-07'), [series('old', until='2027-01-31')], []) == []


def test_once_against_weekly_and_weekly_against_once():
    single = series('single', first='2027-01-10', until='2027-01-10', recurrence='once')
    assert definition_conflicts(series('weekly'), [single], [])[0].date == '2027-01-10'
    assert definition_conflicts(single, [series('weekly')], [])[0].date == '2027-01-10'


def test_cancelled_occurrence_checks_the_next_week_and_finite_series():
    cancellation = OccurrenceException('old', '2027-01-03', is_cancelled=True)
    assert definition_conflicts(series('new'), [series('old')], [cancellation])[0].date == '2027-01-10'
    assert definition_conflicts(series('new'), [series('old', until='2027-01-03')], [cancellation]) == []


def test_changed_hours_can_remove_or_create_conflicts():
    changed = OccurrenceException('old', '2027-01-03', {'start_time': '14:00', 'end_time': '16:00'})
    old = series('old', until='2027-01-03')
    assert definition_conflicts(series('new'), [old], [changed]) == []
    result = definition_conflicts(series('new', '15:00', '17:00'), [old], [changed])
    assert result[0].start_time == '14:00'


def test_deleted_lessons_and_the_series_being_edited_are_excluded():
    old = series('old')
    old.is_deleted = True
    assert definition_conflicts(series('new'), [old], []) == []
    assert definition_conflicts(series('same'), [series('same')], []) == []


def test_end_of_calendar_does_not_overflow():
    final = series('old', first='9999-12-31')
    assert definition_conflicts(series('new', first='9999-12-31'), [final], [])[0].date == '9999-12-31'

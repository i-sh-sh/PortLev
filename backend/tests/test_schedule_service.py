"""AB#151: bounded shared reads, recurrence, isolation and study-window integration."""

from copy import deepcopy
from datetime import date, datetime, timedelta
from unittest.mock import Mock

import pytest

from app import config, schedule_service
from app.schedule_models import LessonDefinition, OccurrenceException
from app.schedule_service import ScheduleUnavailableError, expand_schedule_snapshot, get_user_schedule
from app.schedule_store import ScheduleSnapshot, ScheduleStore, StoredLesson
from app.study_windows import study_windows
from tests.test_schedule_store import FakeFirestore


START = date(2026, 12, 27)


def definition(**changes):
    fields = dict(course_name='151111 - Algorithms', start_time='09:00', end_time='10:00',
                  recurrence='weekly', first_date='2026-12-27', until_date='2027-01-17',
                  room='301', color='#AABBCC', course_id=42, lesson_type='lecture')
    return LessonDefinition(**{**fields, **changes})


@pytest.fixture
def db(monkeypatch):
    database = FakeFirestore()
    monkeypatch.setattr(schedule_service, 'get_db', lambda: database)
    monkeypatch.setattr('app.schedule_store._run_read_transaction', lambda tx, read: read(tx))
    return database


def test_expands_only_occurrences_inside_inclusive_range_and_series_bounds():
    snapshot = ScheduleSnapshot('v1', [
        StoredLesson('weekly', definition()),
        StoredLesson('once', definition(recurrence='once', first_date='2027-01-05', until_date='2027-01-05')),
        StoredLesson('old-once', definition(recurrence='once', first_date='2026-12-27', until_date='2026-12-27')),
        StoredLesson('future', definition(first_date='2027-02-01', until_date='2027-03-01')),
    ], [])
    result = expand_schedule_snapshot(snapshot, date(2026, 12, 28), date(2027, 1, 10))
    assert [(item['id'], item['date']) for item in result.lessons] == [
        ('weekly', '2027-01-03'), ('once', '2027-01-05'), ('weekly', '2027-01-10')]
    assert expand_schedule_snapshot(snapshot, START, START).lessons[0]['date'] == str(START)
    assert expand_schedule_snapshot(snapshot, date(2027, 1, 18), date(2027, 1, 31)).lessons == []


def test_overrides_cancellation_deleted_and_original_series_values():
    base = definition()
    snapshot = ScheduleSnapshot('v2', [StoredLesson('weekly', base), StoredLesson('deleted', base, True)], [
        OccurrenceException('weekly', '2027-01-03', {
            'course_name': 'Changed', 'start_time': '11:00', 'end_time': '12:00', 'room': None}),
        OccurrenceException('weekly', '2027-01-10', is_cancelled=True),
        OccurrenceException('unrelated', '2027-01-03', {'room': 'Wrong'}),
    ])
    before = deepcopy(snapshot)
    result = expand_schedule_snapshot(snapshot, START, date(2027, 1, 17))
    assert [item['date'] for item in result.lessons] == ['2026-12-27', '2027-01-03', '2027-01-17']
    changed = result.lessons[1]
    assert (changed['course_name'], changed['start_time'], changed['end_time'], changed['room']) == (
        'Changed', '11:00', '12:00', None)
    assert changed['series_values'] == dict(course_name=base.course_name, start_time='09:00', end_time='10:00', room='301')
    assert (changed['course_id'], changed['lesson_type'], changed['color']) == (42, 'lecture', '#AABBCC')
    assert snapshot == before


def test_sort_order_is_deterministic_after_time_overrides():
    snapshot = ScheduleSnapshot('v1', [
        StoredLesson('z', definition()), StoredLesson('b', definition()), StoredLesson('a', definition()),
    ], [OccurrenceException('z', str(START), {'start_time': '08:00'})])
    assert [item['id'] for item in expand_schedule_snapshot(snapshot, START, START).lessons] == ['z', 'a', 'b']


@pytest.mark.parametrize('first,start,end,expected', [
    ('0001-01-01', date(9999, 12, 20), date.max, ['9999-12-20', '9999-12-27']),
    ('0001-01-01', date(9999, 12, 28), date.max, []),
    ('9999-12-31', date.max, date.max, ['9999-12-31']),
    ('0001-01-01', date.min, date.min, ['0001-01-01']),
])
def test_long_series_and_calendar_extremes_do_not_expand_the_whole_series(first, start, end, expected):
    snapshot = ScheduleSnapshot('v1', [StoredLesson('weekly', definition(first_date=first, until_date='9999-12-31'))], [])
    assert [item['date'] for item in expand_schedule_snapshot(snapshot, start, end).lessons] == expected


@pytest.mark.parametrize('uid', [None, '', '   ', 'alice/other', 42])
def test_missing_or_invalid_user_fails_before_database_access(uid, monkeypatch):
    database = Mock()
    monkeypatch.setattr(schedule_service, 'get_db', database)
    with pytest.raises(ValueError):
        get_user_schedule(uid, START, START)
    database.assert_not_called()


@pytest.mark.parametrize('start,end', [
    ('2026-12-27', START), (START, None), (datetime(2026, 12, 27), START),
    (START + timedelta(days=1), START), (START, START + timedelta(days=366)),
])
def test_invalid_ranges_fail_before_database_access(start, end, monkeypatch):
    database = Mock()
    monkeypatch.setattr(schedule_service, 'get_db', database)
    with pytest.raises(ValueError):
        get_user_schedule('alice', start, end)
    database.assert_not_called()


def test_range_limit_counts_both_endpoints_and_is_configurable(db, monkeypatch):
    monkeypatch.setattr(config, 'SCHEDULE_MAX_RANGE_DAYS', 366)
    assert get_user_schedule('alice', START, START + timedelta(days=365)).lessons == []
    monkeypatch.setattr(config, 'SCHEDULE_MAX_RANGE_DAYS', 14)
    assert get_user_schedule('alice', START, START + timedelta(days=13)).lessons == []
    with pytest.raises(ValueError):
        get_user_schedule('alice', START, START + timedelta(days=14))
    assert len(db.transactions) == 2


def test_empty_and_populated_reads_are_personal_read_only_and_not_cached(db):
    empty = get_user_schedule('bob', START, START)
    assert empty.to_dict() == dict(start_date=str(START), end_date=str(START), schedule_version='0', lessons=[])
    store = ScheduleStore(db, 'alice')
    lesson_id = store.create_lesson(definition())
    before = deepcopy(db.records)
    result = get_user_schedule('alice', START, START)
    assert result.schedule_version == store.get_version()
    assert [item['id'] for item in result.lessons] == [lesson_id]
    assert set(result.lessons[0]) == {'id', 'date', 'series_values', *definition().to_dict()}
    assert db.records == before
    store.save_exception(OccurrenceException(lesson_id, str(START), is_cancelled=True))
    reloaded = get_user_schedule('alice', START, START)
    assert reloaded.lessons == []
    assert reloaded.schedule_version != result.schedule_version
    assert get_user_schedule('bob', START, START).to_dict() == empty.to_dict()
    assert all(tx.read_only for tx in db.transactions)


def test_data_and_version_come_from_the_same_snapshot_during_concurrent_write(db, monkeypatch):
    store = ScheduleStore(db, 'alice')
    lesson_id = store.create_lesson(definition())
    version = store.get_version()
    original = ScheduleStore.list_lessons

    def write_during_read(self, *, transaction=None):
        store.create_lesson(definition(start_time='12:00', end_time='13:00'))
        return original(self, transaction=transaction)

    monkeypatch.setattr(ScheduleStore, 'list_lessons', write_during_read)
    result = get_user_schedule('alice', START, START)
    assert result.schedule_version == version
    assert [item['id'] for item in result.lessons] == [lesson_id]
    assert store.get_version() != version


@pytest.mark.parametrize('failure_at', ['client', 'read', 'data'])
def test_failures_are_explicit_and_do_not_expose_storage_details(db, monkeypatch, failure_at):
    if failure_at == 'client':
        monkeypatch.setattr(schedule_service, 'get_db', Mock(side_effect=RuntimeError('private credentials')))
    elif failure_at == 'read':
        monkeypatch.setattr(db, 'transaction', Mock(side_effect=RuntimeError('private credentials')))
    else:
        db.records[('users', 'alice', 'scheduleLessons', 'bad')] = {'course_name': 'invalid record'}
    with pytest.raises(ScheduleUnavailableError) as error:
        get_user_schedule('alice', START, START)
    assert 'private' not in str(error.value)


def test_real_service_output_feeds_study_windows_with_overrides_and_weekend_rules(db):
    store = ScheduleStore(db, 'alice')
    moved = store.create_lesson(definition())
    cancelled = store.create_lesson(definition(start_time='12:00', end_time='13:00'))
    store.save_exception(OccurrenceException(moved, str(START), {'start_time': '10:00', 'end_time': '11:00'}))
    store.save_exception(OccurrenceException(cancelled, str(START), is_cancelled=True))
    for day, start, end in [('2027-01-01', '22:00', '23:00'), ('2027-01-02', '10:00', '12:00')]:
        store.create_lesson(definition(recurrence='once', first_date=day, until_date=day, start_time=start, end_time=end))
    result = get_user_schedule('alice', START, date(2027, 1, 2))
    assert [item['date'] for item in result.lessons] == ['2026-12-27', '2027-01-01', '2027-01-02']
    windows = study_windows(result.lessons, result.start_date, result.end_date)
    assert [(item.start_time, item.end_time) for item in windows if item.date == str(START)] == [
        ('08:00', '10:00'), ('11:15', '22:30')]
    assert [(item.start_time, item.end_time) for item in windows if item.date == '2027-01-01'] == [('08:00', '13:00')]
    assert not [item for item in windows if item.date == '2027-01-02']

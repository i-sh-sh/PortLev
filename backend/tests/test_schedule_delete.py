"""Permanent personal lesson deletion and bounded history cleanup (AB#106–108, AB#156)."""
from copy import deepcopy
from datetime import date, timedelta

import pytest

from app import schedule_cleanup
from app.routers import schedule
from app.schedule_cleanup import cleanup_expired_lessons
from app.schedule_store import ScheduleStore
from tests.test_schedule_routes import db, client, HEADERS, payload
from tests.test_schedule_edit import create, stored, override, week


def remove(id, headers=HEADERS, **params):
    return client.delete(f'/api/schedule/lessons/{id}', headers=headers, params=params or {'scope': 'series'})


def test_delete_persists_hides_every_week_and_releases_conflicts(db):
    id = create()
    other = create(start_time='12:00', end_time='14:00')
    original = deepcopy(stored(db, id))
    day = original['first_date']
    override(db, id, day, {'room': 'Personal room'})
    version = week(day)['schedule_version']
    response = remove(id)
    assert response.status_code == 204
    assert response.content == b''
    assert response.headers['cache-control'] == 'no-store'
    assert stored(db, id) == {**original, 'is_deleted': True}
    for day_to_read in (day, str(date.fromisoformat(day) + timedelta(days=7))):
        reloaded = week(day_to_read)
        assert [item['id'] for item in reloaded['lessons']] == [other]
        assert reloaded['schedule_version'] != version
    assert ScheduleStore(db, 'alice').get_lesson(id) is None
    assert client.patch(f'/api/schedule/lessons/{id}?scope=series', json={'room': 'New'}, headers=HEADERS).status_code == 404
    # New saves ignore the deleted lesson, even if it has occurrence overrides.
    new = client.post('/api/schedule/lessons', json=payload(), headers=HEADERS)
    assert new.status_code == 201
    assert new.json()['created_lesson_ids'] != [id]


def test_retry_is_idempotent_and_does_not_change_version(db):
    id = create()
    assert remove(id).status_code == 204
    previous = deepcopy(db.records)
    assert remove(id).status_code == 204
    assert db.records == previous


def test_delete_requires_auth_and_isolates_users(db):
    id = create()
    previous = deepcopy(db.records)
    assert remove(id, headers={}).status_code == 401
    assert remove(id, headers={'Authorization': 'Bearer bob'}).status_code == 404
    assert remove('missing').status_code == 404
    assert db.records == previous


@pytest.mark.parametrize('params', [{'scope': 'occurrence'}, {'scope': 'invalid'},
    {'scope': 'series', 'date': '2026-12-27'}, {'scope': 'series', 'date': 'invalid'}])
def test_delete_has_no_week_specific_option(db, params):
    id = create()
    previous = deepcopy(db.records)
    assert remove(id, **params).status_code == 422
    assert db.records == previous


def test_failure_keeps_lesson_and_safe_retry_succeeds(db, monkeypatch):
    id = create()
    previous = deepcopy(db.records)
    with monkeypatch.context() as patch:
        patch.setattr(db, 'transaction', lambda: (_ for _ in ()).throw(RuntimeError('private connection details')))
        response = remove(id)
    assert response.status_code == 503
    assert 'private' not in response.text
    assert db.records == previous
    assert remove(id).status_code == 204


def seed(db, id, until, *, user='alice', deleted=False, recurrence='weekly'):
    fields = dict(course_name=id, start_time='09:00', end_time='10:00', recurrence=recurrence,
                  first_date=until if recurrence == 'once' else '2020-01-01', until_date=until, is_deleted=deleted)
    db.records[('users', user, 'scheduleLessons', id)] = fields


def test_cleanup_boundary_active_series_exceptions_and_user_isolation(db):
    today = date(2027, 2, 1)
    boundary = str(today - timedelta(days=30))
    seed(db, 'old', '2026-12-01', deleted=True)
    seed(db, 'once', boundary, recurrence='once')
    seed(db, 'too-new', str(today - timedelta(days=29)))
    seed(db, 'permanent', '9999-12-31')
    seed(db, 'deleted-permanent', '9999-12-31', deleted=True)
    seed(db, 'bob-old', '2026-12-01', user='bob')
    override(db, 'old', '2020-01-01', {'room': 'Old'})
    override(db, 'permanent', '2020-01-01', {'room': 'Keep'})
    profile = deepcopy(db.records[('users', 'alice')])
    assert cleanup_expired_lessons(db, 'alice', today) == 3
    assert {item.id for item in ScheduleStore(db, 'alice').list_lessons()} == {'too-new', 'permanent'}
    assert ('users', 'alice', 'scheduleLessons', 'deleted-permanent') in db.records
    assert ('users', 'alice', 'scheduleExceptions', 'old:2020-01-01') not in db.records
    assert ('users', 'alice', 'scheduleExceptions', 'permanent:2020-01-01') in db.records
    assert ('users', 'bob', 'scheduleLessons', 'bob-old') in db.records
    assert db.records[('users', 'alice')] == profile
    previous = deepcopy(db.records)
    assert cleanup_expired_lessons(db, 'alice', today) == 0
    assert db.records == previous
    metadata = db.records[('users', 'alice', 'scheduleMetadata', 'current')]
    version = metadata['schedule_version']
    assert cleanup_expired_lessons(db, 'alice', today + timedelta(days=1)) == 1
    assert ScheduleStore(db, 'alice').get_version() != version


def test_empty_cleanup_keeps_version_and_new_user_is_readable(db):
    assert cleanup_expired_lessons(db, 'bob', date(2027, 2, 1)) == 0
    store = ScheduleStore(db, 'bob')
    assert store.get_version() == '0'
    assert store.list_lessons() == []
    assert cleanup_expired_lessons(db, 'bob', date(2027, 2, 2)) == 0
    assert store.get_version() == '0'


def test_cleanup_respects_write_budget_and_finishes_large_history_on_later_days(db, monkeypatch):
    monkeypatch.setattr(schedule_cleanup, 'MAX_CLEANUP_DELETES', 2)
    today = date(2027, 2, 1)
    seed(db, 'old', '2026-12-01')
    for day in ('2020-01-01', '2020-01-08', '2020-01-15'):
        override(db, 'old', day, {}, cancelled=True)
    assert cleanup_expired_lessons(db, 'alice', today) == 2
    assert ('users', 'alice', 'scheduleLessons', 'old') in db.records
    assert len([key for key in db.records if 'scheduleExceptions' in key]) == 1
    assert cleanup_expired_lessons(db, 'alice', today + timedelta(days=1)) == 2
    assert not [key for key in db.records if 'scheduleLessons' in key or 'scheduleExceptions' in key]


def test_cleanup_rechecks_concurrent_series_extension(db, monkeypatch):
    seed(db, 'old', '2026-12-01')
    original_transaction = db.transaction
    attempts = []

    def retrying(callback):
        def run(transaction):
            # First attempt sees expired data. Firestore discards it after a conflict.
            callback(transaction)
            attempts.append(True)
            stored(db, 'old')['until_date'] = '9999-12-31'
            retry = original_transaction()
            result = callback(retry)
            retry.commit()
            return result
        return run

    monkeypatch.setattr(schedule_cleanup.firestore, 'transactional', retrying)
    assert cleanup_expired_lessons(db, 'alice', date(2027, 2, 1)) == 0
    assert attempts
    assert stored(db, 'old')['until_date'] == '9999-12-31'


def test_weekly_response_schedules_cleanup_after_read_and_ignores_maintenance_failure(db, monkeypatch):
    calls = []
    monkeypatch.setattr(schedule, 'run_schedule_cleanup', lambda database, uid: calls.append((database, uid)))
    id = create()
    week(stored(db, id)['first_date'])
    assert calls == [(db, 'alice')]
    monkeypatch.setattr(schedule_cleanup, 'cleanup_expired_lessons', lambda *args: (_ for _ in ()).throw(RuntimeError('offline')))
    # The maintenance wrapper catches errors instead of breaking an already sent response.
    assert schedule_cleanup.run_schedule_cleanup(db, 'alice') is None

"""Transactional lesson editing, recurrence overrides, validation and isolation."""
from copy import deepcopy
from datetime import date, timedelta

import pytest

from tests.test_schedule_routes import db, client, HEADERS, payload


def create(**changes):
    result = client.post('/api/schedule/lessons', json=payload(**changes), headers=HEADERS)
    assert result.status_code == 201
    return result.json()['created_lesson_ids'][0]


def edit(id, body, **params):
    return client.patch(f'/api/schedule/lessons/{id}', params=params or {'scope': 'series'}, json=body, headers=HEADERS)


def stored(db, id):
    return db.records[('users', 'alice', 'scheduleLessons', id)]


def override(db, id, day, changes, cancelled=False):
    db.records[('users', 'alice', 'scheduleExceptions', f'{id}:{day}')] = {
        'lesson_id': id, 'date': day, 'changes': changes, 'is_cancelled': cancelled}


def week(day):
    value = date.fromisoformat(day)
    sunday = value - timedelta(days=(value.weekday() + 1) % 7)
    result = client.get('/api/schedule', params={'week_start': str(sunday)}, headers=HEADERS)
    assert result.status_code == 200
    return result.json()


def test_series_edit_is_partial_persistent_and_preserves_metadata(db):
    id = create()
    previous = deepcopy(stored(db, id))
    version = week(previous['first_date'])['schedule_version']
    result = edit(id, {'course_name': '  שם חדש  ', 'room': ' בניין 5 ', 'start_time': '08:00'})
    assert result.status_code == 204
    assert not result.content
    assert result.headers['cache-control'] == 'no-store'
    assert stored(db, id) == {**previous, 'course_name': 'שם חדש', 'room': 'בניין 5', 'start_time': '08:00'}
    reloaded = week(previous['first_date'])
    assert reloaded['schedule_version'] != version
    assert reloaded['lessons'][0]['course_name'] == 'שם חדש'
    assert week(str(date.fromisoformat(previous['first_date']) + timedelta(days=7)))['lessons'][0]['room'] == 'בניין 5'
    assert edit(id, {'room': None}).status_code == 204
    assert stored(db, id)['room'] is None


def test_occurrence_edit_merges_previous_override_without_changing_other_weeks(db):
    id = create()
    original = deepcopy(stored(db, id))
    day = original['first_date']
    override(db, id, day, {'room': 'Room override'})
    result = edit(id, {'course_name': 'One week', 'start_time': '08:00'}, scope='occurrence', date=day)
    assert result.status_code == 204
    assert stored(db, id) == original
    current = week(day)['lessons'][0]
    assert current['room'] == 'Room override'
    assert current['course_name'] == 'One week'
    assert current['start_time'] == '08:00'
    assert current['series_values']['course_name'] == original['course_name']
    assert week(str(date.fromisoformat(day) + timedelta(days=7)))['lessons'][0]['course_name'] == original['course_name']
    # Retrying an absolute PATCH does not create a second exception.
    assert edit(id, {'course_name': 'One week', 'start_time': '08:00'}, scope='occurrence', date=day).status_code == 204
    assert len([key for key in db.records if 'scheduleExceptions' in key]) == 1


def test_series_edits_preserve_existing_overrides(db):
    id = create()
    day = stored(db, id)['first_date']
    override(db, id, day, {'room': 'Personal room'})
    assert edit(id, {'room': 'Series room', 'course_name': 'New name'}).status_code == 204
    current = week(day)['lessons'][0]
    assert current['room'] == 'Personal room'
    assert current['course_name'] == 'New name'
    assert current['series_values']['room'] == 'Series room'


@pytest.mark.parametrize('body', [{}, {'course_name': ''}, {'course_name': ' '}, {'course_name': None},
    {'start_time': None}, {'end_time': '25:00'}, {'start_time': '12:00'}, {'room': 42},
    {'room': 'x' * 121}, {'course_name': 'x' * 501}, {'course_id': 8}, {'lesson_type': 'lecture'}])
def test_invalid_patch_never_writes(db, body):
    id = create()
    previous = deepcopy(db.records)
    assert edit(id, body).status_code == 422
    assert db.records == previous


@pytest.mark.parametrize('params,status', [({}, 422), ({'scope': 'bad'}, 422),
    ({'scope': 'occurrence'}, 422), ({'scope': 'series', 'date': '2026-12-27'}, 422),
    ({'scope': 'occurrence', 'date': 'invalid'}, 422),
    ({'scope': 'occurrence', 'date': '2000-01-01'}, 404)])
def test_scope_and_dates_are_validated(db, params, status):
    id = create()
    previous = deepcopy(db.records)
    result = client.patch(f'/api/schedule/lessons/{id}', params=params, json={'room': 'New'}, headers=HEADERS)
    assert result.status_code == status
    assert db.records == previous


def test_cannot_edit_missing_deleted_or_other_users_lesson(db):
    id = create()
    path = f'/api/schedule/lessons/{id}?scope=series'
    previous = deepcopy(db.records)
    assert client.patch(path, json={'room': 'New'}).status_code == 401
    assert client.patch(path, json={'room': 'New'}, headers={'Authorization': 'Bearer bob'}).status_code == 404
    assert edit('missing', {'room': 'New'}).status_code == 404
    assert db.records == previous
    stored(db, id)['is_deleted'] = True
    assert edit(id, {'room': 'New'}).status_code == 404


def test_conflict_blocks_series_and_occurrence_atomically_then_allows_adjacent(db):
    first = create()
    second = create(start_time='12:00', end_time='14:00')
    day = stored(db, first)['first_date']
    for params in ({'scope': 'series'}, {'scope': 'occurrence', 'date': day}):
        previous = deepcopy(db.records)
        result = edit(second, {'start_time': '10:00'}, **params)
        assert result.status_code == 409
        assert result.json()['code'] == 'schedule_conflict'
        assert result.json()['conflicts'][0]['id'] == first
        assert db.records == previous
    assert edit(second, {'start_time': '11:15'}).status_code == 204


def test_series_edit_checks_future_overrides_and_rejects_invalid_combination(db):
    first = create()
    second = create(start_time='12:00', end_time='14:00')
    day = str(date.fromisoformat(stored(db, first)['first_date']) + timedelta(days=14))
    override(db, first, day, {'start_time': '14:00', 'end_time': '16:00'})
    previous = deepcopy(db.records)
    result = edit(second, {'start_time': '14:30', 'end_time': '16:30'})
    assert result.status_code == 409
    assert result.json()['conflicts'][0]['date'] == day
    assert db.records == previous
    override(db, second, day, {'end_time': '12:30'})
    previous = deepcopy(db.records)
    assert edit(second, {'start_time': '13:00'}).status_code == 422
    assert db.records == previous


def test_cancelled_occurrence_cannot_be_edited_and_does_not_block_another_edit(db):
    first = create()
    second = create(start_time='12:00', end_time='14:00')
    day = stored(db, first)['first_date']
    override(db, first, day, {}, cancelled=True)
    assert edit(first, {'room': 'New'}, scope='occurrence', date=day).status_code == 404
    assert edit(second, {'start_time': '10:00'}, scope='occurrence', date=day).status_code == 204


def test_once_lesson_edit_preserves_recurrence(db):
    id = create()
    stored(db, id).update(recurrence='once', until_date=stored(db, id)['first_date'])
    day = stored(db, id)['first_date']
    assert edit(id, {'room': None}, scope='occurrence', date=day).status_code == 204
    assert stored(db, id)['recurrence'] == 'once'
    assert not [key for key in db.records if 'scheduleExceptions' in key]

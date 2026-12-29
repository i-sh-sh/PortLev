"""AB#151: the weekly API and assistant consume the same authenticated schedule."""

from copy import deepcopy
from datetime import date, datetime
from unittest.mock import Mock

import pytest

from app import assistant_schedule, schedule_service
from app.routers import schedule
from app.schedule_service import get_user_schedule
from app.schedule_store import ScheduleStore
from tests.test_assistant_schedule import sample_snapshot
from tests.test_schedule_routes import HEADERS, client, db


START, END = date(2026, 12, 27), date(2027, 1, 2)


@pytest.fixture
def personal_schedule(db, monkeypatch):
    monkeypatch.setattr(schedule_service, 'get_db', lambda: db)
    monkeypatch.setattr(assistant_schedule, 'israel_today', lambda now=None: date(2026, 12, 29))
    # Keep maintenance separate from the shared read, as in production.
    monkeypatch.setattr(schedule, 'run_schedule_cleanup', lambda *args: None)
    snapshot = sample_snapshot()
    for stored in snapshot.lessons:
        db.records[('users', 'alice', 'scheduleLessons', stored.id)] = {
            **stored.lesson.to_dict(), 'is_deleted': stored.is_deleted}
    for exception in snapshot.exceptions:
        db.records[('users', 'alice', 'scheduleExceptions', f'{exception.lesson_id}:{exception.date}')] = exception.to_dict()
    db.records[('users', 'alice', 'scheduleMetadata', 'current')] = {'schedule_version': snapshot.schedule_version}
    bob_lesson = deepcopy(snapshot.lessons[0].lesson)
    bob_lesson.course_name = 'Bob only'
    ScheduleStore(db, 'bob').create_lesson(bob_lesson)
    return db


def weekly(headers=HEADERS, **params):
    return client.get('/api/schedule', params={'week_start': str(START), **params}, headers=headers)


def ask(headers=HEADERS, **extra):
    return client.post('/api/assistant/recommend', json={
        'question': 'מה המערכת שלי השבוע?', **extra}, headers=headers)


def comparable(lessons):
    return [(item['id'], item['date'], item['start_time'], item['end_time'], item['room']) for item in lessons]


def test_weekly_and_assistant_match_service_and_keep_their_existing_response_shapes(personal_schedule):
    before = deepcopy(personal_schedule.records)
    expected = get_user_schedule('alice', START, END)
    calendar = weekly()
    assistant = ask()
    assert calendar.status_code == assistant.status_code == 200
    assert calendar.json() == dict(week_start=str(START), week_end=str(END),
                                   schedule_version=expected.schedule_version, lessons=expected.lessons)
    body = assistant.json()
    assert body['intent'] == 'schedule'
    assert body['schedule_version'] == expected.schedule_version
    assert body['data_version'] == f'schedule:{expected.schedule_version}'
    assert body['recommendations'] == []
    assert comparable(body['lessons']) == comparable(expected.lessons)
    assert body['lessons'][0]['room_display'] == 'מיקום לא ידוע'
    assert body['lessons'][0]['course_name'] == 'אוטומטים ושפות פורמליות'
    assert body['lessons'][0]['lesson_type'] == 'practice'
    assert 'series_values' in calendar.json()['lessons'][0]
    assert 'series_values' not in body['lessons'][0]
    assert calendar.headers['cache-control'] == assistant.headers['cache-control'] == 'no-store'
    assert personal_schedule.records == before


def test_both_routes_ignore_spoofed_uid_and_require_authentication(personal_schedule):
    assert comparable(weekly(uid='bob').json()['lessons']) == comparable(ask(uid='bob', user_id='bob').json()['lessons'])
    bob_headers = {'Authorization': 'Bearer bob'}
    assert {item['course_name'] for item in weekly(bob_headers).json()['lessons']} == {'Bob only'}
    assert {item['course_name'] for item in ask(bob_headers).json()['lessons']} == {'Bob only'}
    assert weekly(headers={}).status_code == ask(headers={}).status_code == 401


def test_edit_and_delete_are_visible_to_all_readers_without_stale_versions(personal_schedule):
    before = weekly().json()['schedule_version']
    edited = client.patch('/api/schedule/lessons/l1', params={'scope': 'series'},
                          json={'room': 'New series room'}, headers=HEADERS)
    assert edited.status_code == 204
    after_edit = weekly().json()
    assert after_edit['schedule_version'] != before
    assert comparable(after_edit['lessons']) == comparable(ask().json()['lessons'])
    assert next(item for item in after_edit['lessons'] if item['id'] == 'l1')['series_values']['room'] == 'New series room'
    # The occurrence override remains in place after a series edit.
    assert next(item for item in after_edit['lessons'] if item['id'] == 'l1')['room'] == 'בניין שרייבר 410'
    assert client.delete('/api/schedule/lessons/l3', headers=HEADERS).status_code == 204
    after_delete = ask().json()
    assert after_delete['schedule_version'] != after_edit['schedule_version']
    assert all(item['id'] != 'l3' for item in after_delete['lessons'])
    assert comparable(after_delete['lessons']) == comparable(weekly().json()['lessons'])


def test_study_recommendation_uses_shared_occurrences_and_refreshes_after_an_edit(personal_schedule, monkeypatch):
    monkeypatch.setattr('app.assistant_study._israel_now', lambda now=None: datetime(2026, 12, 29, 8))
    before = ask(question='מתי כדאי לי ללמוד היום?').json()
    # l4 is cancelled: its original 16:00 lesson must not split the free window.
    assert before['intent'] == 'study'
    assert before['study']['start_time'] == '14:15'
    assert before['study']['end_time'] == '22:30'
    assert before['schedule_version'] == get_user_schedule('alice', START, END).schedule_version
    response = client.patch('/api/schedule/lessons/l1', params={'scope': 'series'},
                            json={'end_time': '15:00'}, headers=HEADERS)
    assert response.status_code == 204
    after = ask(question='מתי כדאי לי ללמוד היום?').json()
    assert after['study']['start_time'] == '15:15'
    assert after['schedule_version'] != before['schedule_version']
    assert after['schedule_version'] == weekly().json()['schedule_version']


@pytest.mark.parametrize('failure_at', ['client', 'snapshot', 'invalid_override'])
def test_read_failures_return_503_instead_of_an_empty_schedule(personal_schedule, monkeypatch, failure_at):
    if failure_at == 'client':
        failure = Mock(side_effect=RuntimeError('private connection details'))
        monkeypatch.setattr(schedule, 'get_db', failure)
        monkeypatch.setattr(schedule_service, 'get_db', failure)
    elif failure_at == 'snapshot':
        monkeypatch.setattr(ScheduleStore, 'read_snapshot', Mock(side_effect=RuntimeError('private connection details')))
    else:
        key = ('users', 'alice', 'scheduleExceptions', 'l1:2026-12-29')
        personal_schedule.records[key]['changes'] = {'start_time': '23:00'}
    for response in (weekly(), ask(), ask(question='מתי כדאי לי ללמוד השבוע?')):
        assert response.status_code == 503
        assert 'private' not in response.text
        assert 'lessons' not in response.json()


@pytest.mark.parametrize('value', ['2026-12-28', '2026-02-30', 'invalid', '9999-12-26'])
def test_weekly_range_is_validated_before_reading(personal_schedule, monkeypatch, value):
    read = Mock(side_effect=AssertionError('must not read'))
    monkeypatch.setattr(schedule, 'get_user_schedule', read)
    assert weekly(week_start=value).status_code == 422
    read.assert_not_called()

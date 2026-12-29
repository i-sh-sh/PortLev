"""Manual schedule routes use the existing store and isolate each user's data."""
from copy import deepcopy
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from app import firebase
from app.main import app
from app.routers import schedule
from tests.test_schedule_store import FakeFirestore

client = TestClient(app)
HEADERS = {'Authorization': 'Bearer alice'}


@pytest.fixture
def db(monkeypatch):
    class Database(FakeFirestore):
        def transaction(self, *, read_only=False):
            transaction = self.batch()
            transaction.records = deepcopy(self.records)
            return transaction

    database = Database()
    database.records[('users', 'alice')] = {'moodleSelectedCourses': [{'id': 42, 'fullname': 'קורס לדוגמה'}]}
    monkeypatch.setattr(schedule, 'get_db', lambda: database)
    def verify(token):
        if token not in ('alice', 'bob'):
            raise HTTPException(401, 'Login required')
        return firebase.User(uid=token, email=None, name=None)
    monkeypatch.setattr(firebase, 'verify_id_token', verify)
    def transactional(callback):
        def run(transaction):
            result = callback(transaction)
            transaction.commit()
            return result
        return run
    monkeypatch.setattr(schedule.firestore, 'transactional', transactional)
    monkeypatch.setattr('app.schedule_store._run_read_transaction', lambda transaction, callback: callback(transaction))
    return database


def payload(**changes):
    lesson = dict(course_id=42, weekday=1, start_time='09:30', end_time='11:15', lesson_type='practice', room='ישראל 304')
    lesson.update(changes)
    return {'request_id': str(uuid4()), 'lessons': [lesson]}


def test_create_reload_and_retry_are_personal_and_idempotent(db):
    request = payload()
    result = client.post('/api/schedule/lessons', json=request, headers=HEADERS)
    assert result.status_code == 201
    lesson_id = result.json()['created_lesson_ids'][0]
    assert client.post('/api/schedule/lessons', json=request, headers=HEADERS).json() == result.json()
    saved = db.records[('users', 'alice', 'scheduleLessons', lesson_id)]
    assert saved['course_name'] == 'קורס לדוגמה'
    assert saved['lesson_type'] == 'practice'
    assert saved['room'] == 'ישראל 304'
    week = schedule.date.fromisoformat(saved['first_date']) - schedule.timedelta(days=1)
    response = client.get('/api/schedule', params={'week_start': str(week)}, headers=HEADERS)
    assert response.status_code == 200
    assert response.json()['lessons'][0]['start_time'] == '09:30'
    next_week = week + schedule.timedelta(days=7)
    assert len(client.get('/api/schedule', params={'week_start': str(next_week)}, headers=HEADERS).json()['lessons']) == 1
    assert client.get('/api/schedule', params={'week_start': str(week)}, headers={'Authorization': 'Bearer bob'}).json()['lessons'] == []
    assert client.get('/api/schedule/courses', headers=HEADERS).json()['courses'][0]['fullname'] == 'קורס לדוגמה'


def test_invalid_inputs_and_overlap_do_not_save(db):
    for changes in ({'weekday': 6}, {'course_id': 99}, {'start_time': '13:00', 'end_time': '12:00'}, {'room': '  '}):
        assert client.post('/api/schedule/lessons', json=payload(**changes), headers=HEADERS).status_code == 422
    assert client.post('/api/schedule/lessons', json=payload()).status_code == 401
    assert client.post('/api/schedule/lessons', json=payload(), headers=HEADERS).status_code == 201
    result = client.post('/api/schedule/lessons', json=payload(start_time='10:00'), headers=HEADERS)
    assert result.status_code == 409
    assert len([key for key in db.records if 'scheduleLessons' in key]) == 1


def test_conflict_details_and_atomic_failure(db):
    first = client.post('/api/schedule/lessons', json=payload(), headers=HEADERS)
    previous = deepcopy(db.records)
    result = client.post('/api/schedule/lessons', json=payload(start_time='10:00'), headers=HEADERS)
    assert result.status_code == 409
    body = result.json()
    assert body['code'] == 'schedule_conflict'
    assert body['conflicts'][0]['id'] == first.json()['created_lesson_ids'][0]
    assert body['conflicts'][0]['course_name'] == 'קורס לדוגמה'
    assert body['conflicts'][0]['start_time'] == '09:30'
    assert 'קורס לדוגמה' in body['detail']
    assert result.headers['cache-control'] == 'no-store'
    assert db.records == previous
    assert client.post('/api/schedule/lessons', json=payload(start_time='11:15', end_time='12:30'), headers=HEADERS).status_code == 201


def test_request_id_conflict_has_a_separate_code(db):
    request = payload()
    assert client.post('/api/schedule/lessons', json=request, headers=HEADERS).status_code == 201
    request['lessons'][0]['room'] = 'Other'
    result = client.post('/api/schedule/lessons', json=request, headers=HEADERS)
    assert result.status_code == 409
    assert result.json()['code'] == 'request_id_reused'
    assert 'conflicts' not in result.json()


def test_conflicts_include_exception_times_from_this_user_only(db):
    first = client.post('/api/schedule/lessons', json=payload(), headers=HEADERS)
    id = first.json()['created_lesson_ids'][0]
    day = db.records[('users', 'alice', 'scheduleLessons', id)]['first_date']
    db.records[('users', 'alice', 'scheduleExceptions', f'{id}:{day}')] = {
        'lesson_id': id, 'date': day, 'changes': {'start_time': '13:00', 'end_time': '15:00'}, 'is_cancelled': False}
    result = client.post('/api/schedule/lessons', json=payload(start_time='14:00', end_time='16:00'), headers=HEADERS)
    assert result.status_code == 409
    assert result.json()['conflicts'][0]['start_time'] == '13:00'

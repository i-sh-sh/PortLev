"""AB#194-196: two students in one course edit their lessons, then ask the assistant."""

from datetime import datetime

import pytest

from app import assistant_ranking, schedule_service
from app.assistant_schedule import _clean_course_title
from app.schedule_store import ScheduleStore
from tests.test_schedule_edit import create, edit
from tests.test_schedule_routes import HEADERS, client, db, payload

BOB = {'Authorization': 'Bearer bob'}
LESSONS = 'מה המערכת שלי ביום שלישי?'
STUDY = 'מתי כדאי לי ללמוד ביום שלישי?'
# A personal name may contain a number and a dash; it is not a Moodle course code.
CHANGES = {'course_name': 'אלגו 2 - עם דני', 'start_time': '13:00', 'end_time': '15:00', 'room': 'בית הדפוס 7'}


class SundayMorning(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 27, 7, tzinfo=tz)


@pytest.fixture
def lesson_ids(db, monkeypatch):
    """Same course and day, different hours and rooms."""
    monkeypatch.setattr(schedule_service, 'get_db', lambda: db)
    monkeypatch.setattr('app.routers.assistant.get_db', lambda: db, raising=False)  # used from AB#213 on
    for module in ('routers.schedule', 'assistant_schedule', 'assistant_study'):
        monkeypatch.setattr(f'app.{module}.datetime', SundayMorning)
    course = {'moodleSelectedCourses': [{'id': 42, 'fullname': '151111.2.5787 - אלגוריתמים'}]}
    db.records[('users', 'alice')] = db.records[('users', 'bob')] = course
    alice = create(weekday=2, start_time='09:00', end_time='12:00', room='לב 101')
    bob = client.post('/api/schedule/lessons', headers=BOB, json=payload(
        weekday=2, start_time='16:00', end_time='18:00', room='ישראל 202'))
    assert bob.status_code == 201
    return alice, bob.json()['created_lesson_ids'][0]


def ask(question, headers=HEADERS, **extra):
    response = client.post('/api/assistant/recommend', json={'question': question, **extra}, headers=headers)
    assert response.status_code == 200
    return response.json()


def answers(headers=HEADERS):
    return ask(LESSONS, headers), ask(STUDY, headers)


def card(lesson_id, course_name, start_time, end_time, room):
    """Every field of the lesson card, so an unexpected value cannot hide."""
    return dict(id=lesson_id, course_name=course_name, date='2026-12-29', date_display='29.12.2026',
                weekday_label='יום שלישי', start_time=start_time, end_time=end_time,
                room=room, room_display=room, lesson_type='practice')


def window(answer):
    return answer['study']['start_time'], answer['study']['end_time']


@pytest.mark.parametrize('name, shown', [
    ('151111.2.5787 - אלגוריתמים', 'אלגוריתמים'),
    ('151111.2.5787 – אלגוריתמים', 'אלגוריתמים'),
    ('151111.2.5787 אלגוריתמים', 'אלגוריתמים'),
    ('151111 - אלגוריתמים', '151111 - אלגוריתמים'),
    ('אלגו 2 - עם דני', 'אלגו 2 - עם דני'),
])
def test_only_a_full_moodle_course_code_is_removed(name, shown):
    assert _clean_course_title(name) == shown


def test_the_same_question_returns_each_student_only_their_own_lesson(lesson_ids):
    alice, bob = lesson_ids
    lessons, study = answers()
    assert lessons['lessons'] == [card(alice, 'אלגוריתמים', '09:00', '12:00', 'לב 101')]
    assert window(study) == ('12:15', '22:30')
    lessons, study = answers(BOB)
    assert lessons['lessons'] == [card(bob, 'אלגוריתמים', '16:00', '18:00', 'ישראל 202')]
    assert window(study) == ('08:00', '16:00')


@pytest.mark.parametrize('scope', [{'scope': 'series'}, {'scope': 'occurrence', 'date': '2026-12-29'}])
def test_the_next_answer_uses_the_edited_hours_name_and_room(lesson_ids, scope):
    old_lessons, old_study = answers()
    bob_before = answers(BOB)
    assert edit(lesson_ids[0], CHANGES, **scope).status_code == 204

    lessons, study = answers()
    assert lessons['lessons'] == [card(lesson_ids[0], *CHANGES.values())]
    assert all(value in lessons['summary'] for value in CHANGES.values())
    assert window(study) == ('15:15', '22:30')
    assert lessons['schedule_version'] == study['schedule_version'] != old_study['schedule_version']
    assert lessons['data_version'] != old_lessons['data_version']
    assert answers(BOB) == bob_before


def test_a_deleted_lesson_never_comes_back(lesson_ids):
    # An occurrence override and a retried save must not revive the lesson.
    request = payload(weekday=2, start_time='19:00', end_time='20:00')
    lesson_id = client.post('/api/schedule/lessons', json=request, headers=HEADERS).json()['created_lesson_ids'][0]
    assert edit(lesson_id, {'room': 'לב 9'}, scope='occurrence', date='2026-12-29').status_code == 204
    bob_before = answers(BOB)
    for deleted in (lesson_id, lesson_ids[0]):
        assert client.delete(f'/api/schedule/lessons/{deleted}', headers=HEADERS).status_code == 204
    assert client.post('/api/schedule/lessons', json=request, headers=HEADERS).status_code == 200

    lessons, study = answers()
    assert lessons['lessons'] == []
    assert window(study) == ('08:00', '22:30')
    assert study['schedule_is_empty'] is True
    assert answers(BOB) == bob_before


@pytest.mark.parametrize('question', [LESSONS, STUDY])
def test_an_edit_during_a_request_never_mixes_old_and_new_data(lesson_ids, monkeypatch, question):
    before, bob_before = ask(question), answers(BOB)
    read_lessons = ScheduleStore.list_lessons

    def edit_while_reading(self, *, transaction=None):
        monkeypatch.setattr(ScheduleStore, 'list_lessons', read_lessons)  # edit only once
        assert edit(lesson_ids[0], CHANGES).status_code == 204
        return read_lessons(self, transaction=transaction)

    monkeypatch.setattr(ScheduleStore, 'list_lessons', edit_while_reading)
    assert ask(question) == before  # the old version with only the old values

    lessons, study = answers()
    assert lessons['lessons'] == [card(lesson_ids[0], *CHANGES.values())]
    assert window(study) == ('15:15', '22:30')
    assert lessons['schedule_version'] != before['schedule_version']
    assert answers(BOB) == bob_before


def test_schedule_data_never_enters_the_assistant_cache(lesson_ids, monkeypatch):
    cache = {}
    monkeypatch.setattr(assistant_ranking, '_RECOMMEND_CACHE', cache)
    monkeypatch.setenv('AI_PROVIDER', 'mock')
    assignments = [{'id': 1, 'name': 'תרגיל 1', 'courseId': 42, 'status': 'new'}]
    ask(LESSONS, assignments=assignments)
    ask(STUDY, assignments=assignments)
    assert cache == {}
    # The only cached answer is the assignment ranking, and it has no schedule data.
    ask('במה כדאי להתמקד השבוע?', assignments=assignments)
    [(key, (_, cached))] = cache.items()
    assert key[0] == 'alice'
    assert (cached.lessons, cached.study, cached.schedule_version) == ([], None, None)

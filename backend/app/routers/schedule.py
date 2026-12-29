"""Manual weekly lessons backed by the shared schedule store."""
from datetime import date, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import JSONResponse
from google.cloud import firestore
from pydantic import BaseModel, ConfigDict, Field, StrictInt

from app.firebase import CurrentUser, get_db
from app.schedule_models import LessonDefinition
from app.schedule_store import ScheduleStore, StoredLesson
from app.schedule_conflicts import definition_conflicts

router = APIRouter(prefix='/api/schedule', tags=['schedule'])
PASTELS = ['#E4EDF9', '#EDE5F5', '#F9E9DA', '#DDEFE8', '#F5E1E7', '#EDEFCF']


class LessonInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    course_id: StrictInt = Field(gt=0)
    weekday: StrictInt = Field(ge=0, le=5)
    start_time: str
    end_time: str
    lesson_type: Literal['lecture', 'practice']
    room: str = Field(min_length=1, max_length=120)


class CreateRequest(BaseModel):
    request_id: UUID
    lessons: list[LessonInput] = Field(min_length=1, max_length=1)


def selected_courses(profile):
    return [{'id': c['id'], 'fullname': c['fullname']}
            for c in profile.get('moodleSelectedCourses', [])]



@router.get('/courses')
def courses(user: CurrentUser, response: Response):
    response.headers['Cache-Control'] = 'no-store'
    try:
        return {'courses': selected_courses(get_db().collection('users').document(user.uid).get().to_dict() or {})}
    except Exception:
        raise HTTPException(503, 'לא ניתן לטעון את רשימת הקורסים. נסו שוב.') from None


@router.get('')
def weekly_schedule(week_start: date, user: CurrentUser, response: Response):
    response.headers['Cache-Control'] = 'no-store'
    if week_start.weekday() != 6 or week_start > date(9999, 12, 24):
        raise HTTPException(422, 'יש לבחור תאריך של יום ראשון.')
    end = week_start + timedelta(days=6)
    try:
        snapshot = ScheduleStore(get_db(), user.uid).read_snapshot(week_start.isoformat(), end.isoformat())
        exceptions = {(e.lesson_id, e.date): e for e in snapshot.exceptions}
        result = []
        for stored in snapshot.lessons:
            lesson = stored.lesson
            first = date.fromisoformat(lesson.first_date)
            occurrence = week_start + timedelta(days=(first.weekday() + 1) % 7)
            if not lesson.first_date <= occurrence.isoformat() <= lesson.until_date:
                continue
            if lesson.recurrence == 'once' and occurrence != first:
                continue
            exception = exceptions.get((stored.id, occurrence.isoformat()))
            if exception:
                if exception.is_cancelled:
                    continue
                lesson = exception.apply_to(lesson)
            result.append(dict(id=stored.id, date=occurrence.isoformat(), **lesson.to_dict()))
        result.sort(key=lambda lesson: (lesson['date'], lesson['start_time']))
        return {'week_start': week_start.isoformat(), 'week_end': end.isoformat(),
                'schedule_version': snapshot.schedule_version, 'lessons': result}
    except Exception:
        raise HTTPException(503, 'לא ניתן לטעון את מערכת השעות. נסו שוב.') from None


@router.post('/lessons')
def create_lesson(request: CreateRequest, user: CurrentUser, response: Response):
    response.headers['Cache-Control'] = 'no-store'
    db = get_db()
    store = ScheduleStore(db, user.uid)
    request_ref = db.collection('users').document(user.uid).collection('scheduleRequests').document(str(request.request_id))
    document = store.lessons.document()
    payload = request.model_dump(mode='json')

    @firestore.transactional
    def save(transaction):
        previous = request_ref.get(transaction=transaction)
        if previous.exists:
            saved = previous.to_dict()
            if saved['payload'] != payload:
                return {'code': 'request_id_reused', 'detail': 'מזהה השמירה כבר שימש לפרטים אחרים.'}, 409
            return saved['result'], 200
        profile = db.collection('users').document(user.uid).get(transaction=transaction).to_dict() or {}
        item = request.lessons[0]
        course = next((c for c in selected_courses(profile) if c['id'] == item.course_id), None)
        if course is None:
            raise HTTPException(422, 'יש לבחור קורס מתוך הקורסים השמורים שלך.')
        today = datetime.now(ZoneInfo('Asia/Jerusalem')).date()
        sunday = today - timedelta(days=(today.weekday() + 1) % 7)
        try:
            lesson = LessonDefinition(
                course['fullname'], item.start_time, item.end_time, 'weekly',
                (sunday + timedelta(days=item.weekday)).isoformat(), '9999-12-31',
                room=item.room, color=PASTELS[item.course_id % len(PASTELS)],
                course_id=item.course_id, lesson_type=item.lesson_type)
            if not lesson.room:
                raise ValueError('יש להזין בניין וחדר.')
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        # Every writer reads and updates the same metadata to serialize concurrent saves.
        version = store.get_version(transaction=transaction)
        existing = store.list_lessons(transaction=transaction)
        for stored in existing:
            if stored.lesson.to_dict() == lesson.to_dict():
                result = {'created_lesson_ids': [stored.id], 'skipped_duplicates': 1, 'schedule_version': version}
                transaction.set(request_ref, {'payload': payload, 'result': result})
                return result, 200
        exceptions = store.list_exceptions(lesson.first_date, lesson.until_date, transaction=transaction)
        conflicts = definition_conflicts(StoredLesson(document.id, lesson), existing, exceptions)
        if conflicts:
            first = conflicts[0]
            detail = f'השיעור חופף ל־{first.course_name} בתאריך {date.fromisoformat(first.date).strftime("%d.%m.%Y")} בשעות {first.start_time}–{first.end_time}.'
            return {'code': 'schedule_conflict', 'detail': detail,
                    'conflicts': [conflict.to_dict() for conflict in conflicts]}, 409
        version = uuid4().hex
        result = {'created_lesson_ids': [document.id], 'skipped_duplicates': 0, 'schedule_version': version}
        transaction.create(document, {**lesson.to_dict(), 'is_deleted': False})
        transaction.set(store.metadata, {'schedule_version': version}, merge=True)
        transaction.set(request_ref, {'payload': payload, 'result': result})
        return result, 201

    try:
        result, response.status_code = save(db.transaction())
        if response.status_code == 409:
            return JSONResponse(result, status_code=409, headers={'Cache-Control': 'no-store'})
        return result
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503, 'לא ניתן לשמור את השיעור כרגע. נסו שוב.') from None

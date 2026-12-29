"""Manual weekly lessons backed by the shared schedule store."""
from dataclasses import replace
from datetime import date, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Response
from fastapi.responses import JSONResponse
from google.cloud import firestore
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, model_validator

from app.firebase import CurrentUser, get_db
from app.schedule_models import LessonDefinition, OccurrenceException
from app.schedule_store import ScheduleStore, StoredLesson
from app.schedule_conflicts import definition_conflicts
from app.schedule_cleanup import run_schedule_cleanup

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


class LessonChanges(BaseModel):
    model_config = ConfigDict(extra='forbid')
    course_name: StrictStr | None = Field(default=None, min_length=1, max_length=500)
    start_time: StrictStr | None = None
    end_time: StrictStr | None = None
    room: StrictStr | None = Field(default=None, max_length=120)

    @model_validator(mode='after')
    def validate_changes(self):
        if not self.model_fields_set:
            raise ValueError('יש לשלוח לפחות שדה אחד לעריכה.')
        if any(getattr(self, field) is None for field in self.model_fields_set - {'room'}):
            raise ValueError('שם הקורס והשעות אינם יכולים להיות ריקים.')
        return self


def conflict_response(conflicts):
    first = conflicts[0]
    detail = f'השיעור חופף ל־{first.course_name} בתאריך {date.fromisoformat(first.date).strftime("%d.%m.%Y")} בשעות {first.start_time}–{first.end_time}.'
    return JSONResponse({'code': 'schedule_conflict', 'detail': detail,
                         'conflicts': [conflict.to_dict() for conflict in conflicts]},
                        status_code=409, headers={'Cache-Control': 'no-store'})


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
def weekly_schedule(week_start: date, user: CurrentUser, response: Response, background_tasks: BackgroundTasks):
    response.headers['Cache-Control'] = 'no-store'
    if week_start.weekday() != 6 or week_start > date(9999, 12, 24):
        raise HTTPException(422, 'יש לבחור תאריך של יום ראשון.')
    end = week_start + timedelta(days=6)
    try:
        db = get_db()
        snapshot = ScheduleStore(db, user.uid).read_snapshot(week_start.isoformat(), end.isoformat())
        exceptions = {(e.lesson_id, e.date): e for e in snapshot.exceptions}
        result = []
        for stored in snapshot.lessons:
            lesson = stored.lesson
            series_values = {key: lesson.to_dict().get(key) for key in ('course_name', 'start_time', 'end_time', 'room')}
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
            result.append(dict(id=stored.id, date=occurrence.isoformat(), series_values=series_values, **lesson.to_dict()))
        result.sort(key=lambda lesson: (lesson['date'], lesson['start_time']))
        background_tasks.add_task(run_schedule_cleanup, db, user.uid)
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


@router.patch('/lessons/{lesson_id}', status_code=204)
def edit_lesson(lesson_id: str, request: LessonChanges, user: CurrentUser,
                scope: Literal['occurrence', 'series'],
                occurrence_date: date | None = Query(default=None, alias='date')):
    if (scope == 'occurrence') != (occurrence_date is not None):
        raise HTTPException(422, 'לעריכת מופע יש לציין תאריך; לעריכת סדרה אין לשלוח תאריך.')
    db = get_db()
    store = ScheduleStore(db, user.uid)
    changes = request.model_dump(exclude_unset=True)

    @firestore.transactional
    def save(transaction):
        # Reading the shared version serializes edits with creation and other edits.
        store.get_version(transaction=transaction)
        existing = store.list_lessons(transaction=transaction)
        stored = next((item for item in existing if item.id == lesson_id), None)
        if stored is None:
            raise HTTPException(404, 'השיעור לא נמצא במערכת שלך.')
        base = stored.lesson
        exceptions = store.list_exceptions(base.first_date, base.until_date, transaction=transaction)
        own_exceptions = [item for item in exceptions if item.lesson_id == lesson_id]
        current = next((item for item in own_exceptions if item.date == str(occurrence_date)), None)
        try:
            if scope == 'occurrence':
                first = date.fromisoformat(base.first_date)
                if not first <= occurrence_date <= date.fromisoformat(base.until_date) or (
                    (occurrence_date - first).days % 7 if base.recurrence == 'weekly' else occurrence_date != first
                ) or (current and current.is_cancelled):
                    raise HTTPException(404, 'מופע השיעור לא נמצא במערכת שלך.')
                effective = current.apply_to(base) if current else base
                updated = replace(effective, **changes)
                proposed = replace(updated, recurrence='once', first_date=str(occurrence_date), until_date=str(occurrence_date))
                # The proposed occurrence already includes its previous overrides.
                check_exceptions = [item for item in exceptions if item.lesson_id != lesson_id]
            else:
                updated = replace(base, **changes)
                for exception in own_exceptions:
                    exception.apply_to(updated)
                proposed = updated
                check_exceptions = exceptions
        except ValueError as exc:
            raise HTTPException(422, f'לא ניתן לשמור את השינוי: {exc}') from None
        conflicts = definition_conflicts(StoredLesson(lesson_id, proposed), existing, check_exceptions)
        if conflicts:
            return conflict_response(conflicts)
        if scope == 'occurrence' and base.recurrence == 'weekly':
            merged = {**(current.changes if current else {}),
                      **{key: updated.to_dict().get(key) for key in changes}}
            exception = OccurrenceException(lesson_id, str(occurrence_date), merged)
            transaction.set(store._exception_document(lesson_id, str(occurrence_date)), exception.to_dict())
        else:
            transaction.set(store.lessons.document(lesson_id), {**updated.to_dict(), 'is_deleted': False})
        transaction.set(store.metadata, {'schedule_version': uuid4().hex}, merge=True)
        return Response(status_code=204, headers={'Cache-Control': 'no-store'})

    try:
        return save(db.transaction())
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503, 'לא ניתן לשמור את השינויים כרגע. נסו שוב.') from None


@router.delete('/lessons/{lesson_id}', status_code=204)
def delete_lesson(lesson_id: str, user: CurrentUser,
                  scope: Literal['series'] = 'series',
                  occurrence_date: date | None = Query(default=None, alias='date')):
    # The UI manages a permanent weekly template, not individual dates.
    if occurrence_date is not None:
        raise HTTPException(422, 'מחיקת שיעור חלה על השיעור הקבוע; אין לשלוח תאריך.')
    try:
        db = get_db()
        store = ScheduleStore(db, user.uid)
        document = store.lessons.document(lesson_id)

        @firestore.transactional
        def remove(transaction):
            store.get_version(transaction=transaction)
            snapshot = document.get(transaction=transaction)
            if not snapshot.exists:
                raise HTTPException(404, 'השיעור לא נמצא במערכת שלך.')
            if snapshot.to_dict().get('is_deleted', False):
                # A retry after a lost response must not fail or change the version again.
                return
            transaction.set(document, {'is_deleted': True}, merge=True)
            transaction.set(store.metadata, {'schedule_version': uuid4().hex}, merge=True)

        remove(db.transaction())
        return Response(status_code=204, headers={'Cache-Control': 'no-store'})
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503, 'לא ניתן למחוק את השיעור כרגע. נסו שוב.') from None

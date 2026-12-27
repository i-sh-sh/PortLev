"""AB#243/244: per-user assignment edits, kept separate from Moodle data."""
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Response
from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator

from app.firebase import CurrentUser, get_db
from app.moodle_client import MoodleConnectionError
from app.moodle_import import import_assignments
from app.moodle_token_store import MoodleTokenStoreError, load_moodle_token
from app.routers.moodle_preferences import AssignmentId

router = APIRouter(prefix='/api/moodle/preferences/overrides', tags=['moodle'])
NO_STORE = {'Cache-Control': 'no-store'}
AssignmentPathId = Annotated[int, Path(gt=0, le=9007199254740991)]


class EditRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(default=None, min_length=1, max_length=500, strict=True)
    due: Annotated[StrictInt, Field(gt=0, le=253402300799)] | None = None

    @field_validator('name')
    @classmethod
    def nonblank_name(cls, value):
        if not value.strip():
            raise ValueError('Name must not be blank')
        return value


class ResetRequest(BaseModel):
    course_id: AssignmentId


def _collection(user):
    return get_db().collection('users').document(user.uid).collection('moodleAssignmentOverrides')


@router.get('')
def get_overrides(user: CurrentUser, response: Response):
    response.headers.update(NO_STORE)
    try:
        return {'overrides': {doc.id: doc.to_dict() for doc in _collection(user).stream()}}
    except Exception:
        raise HTTPException(503, 'לא ניתן לטעון את העריכות האישיות.', headers=NO_STORE) from None


@router.post('/{assignment_id}')
def save_override(assignment_id: AssignmentPathId, request: EditRequest, user: CurrentUser, response: Response):
    response.headers.update(NO_STORE)
    fields = request.model_dump(exclude_unset=True)
    try:
        document = _collection(user).document(str(assignment_id))
        if fields:
            document.set(fields)
        else:
            document.delete()
        return {'override': fields}
    except Exception:
        raise HTTPException(503, 'לא ניתן לשמור את העריכה האישית.', headers=NO_STORE) from None


@router.post('/{assignment_id}/reset')
def reset_override(assignment_id: AssignmentPathId, request: ResetRequest, user: CurrentUser, response: Response):
    response.headers.update(NO_STORE)
    try:
        token = load_moodle_token(user).get_secret_value()
        result = import_assignments(token, [request.course_id])
    except (MoodleConnectionError, MoodleTokenStoreError) as exc:
        raise HTTPException(exc.status_code, str(exc), headers=NO_STORE) from None
    assignment = next((a for a in result['assignments'] if a['id'] == assignment_id), None)
    if assignment is None:
        raise HTTPException(404, 'המטלה לא התקבלה מ־Moodle. העריכה האישית נשמרה.', headers=NO_STORE)
    try:
        _collection(user).document(str(assignment_id)).delete()
    except Exception:
        raise HTTPException(503, 'לא ניתן לאפס את העריכה האישית.', headers=NO_STORE) from None
    return {'assignment': assignment}

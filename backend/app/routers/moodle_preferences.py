"""personal assignment hiding preferences, independent of moodle data."""
import logging

from fastapi import APIRouter, HTTPException, Response
from google.cloud import firestore
from pydantic import BaseModel, Field, StrictBool

from app.firebase import CurrentUser, get_db

router = APIRouter(prefix='/api/moodle/preferences', tags=['moodle'])
HIDDEN_FIELD = 'moodleHiddenAssignmentIds'
NO_STORE_HEADERS = {'Cache-Control': 'no-store'}
log = logging.getLogger('uvicorn.error')


class HiddenRequest(BaseModel):
    assignment_id: int = Field(gt=0, le=9007199254740991, strict=True)
    hidden: StrictBool


def _hidden_ids(document):
    """read the user's saved assignment ids, or an empty list for a new user."""
    profile = document.get()
    values = (profile.to_dict() or {}).get(HIDDEN_FIELD, []) if profile.exists else []
    return sorted(set(values))


@router.get('/hidden')
def get_hidden(user: CurrentUser, response: Response):
    response.headers['Cache-Control'] = 'no-store'
    try:
        document = get_db().collection('users').document(user.uid)
        return {'hidden_ids': _hidden_ids(document)}
    except Exception as exc:
        log.warning('Could not load hidden assignment ids: %s', type(exc).__name__)
        raise HTTPException(503, 'לא ניתן לטעון את העדפות ההסתרה.', headers=NO_STORE_HEADERS) from None


@router.post('/hidden')
def update_hidden(request: HiddenRequest, user: CurrentUser, response: Response):
    """change a single preference atomically without overwriting other assignments."""
    response.headers['Cache-Control'] = 'no-store'
    try:
        document = get_db().collection('users').document(user.uid)
        change = firestore.ArrayUnion([request.assignment_id]) if request.hidden else firestore.ArrayRemove([request.assignment_id])
        document.set({HIDDEN_FIELD: change}, merge=True)
        return {'hidden_ids': _hidden_ids(document)}
    except Exception as exc:
        log.warning('Could not update hidden assignment ids: %s', type(exc).__name__)
        raise HTTPException(503, 'לא ניתן לשמור את העדפות ההסתרה.', headers=NO_STORE_HEADERS) from None

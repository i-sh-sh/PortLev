"""Moodle sync (Epic #63). Prefix: /api/moodle

Owners: אוראל + יהונתן
  #65 connect with personal token      #66 connection errors
  #76 secure token storage per user    #69 active-semester courses
  #71 import assignments               #72 submission status
Moodle is READ-ONLY: never write to the institution's Moodle.
"""
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, SecretStr

from app.firebase import CurrentUser
from app.moodle_client import MoodleConnectionError, check_moodle_token

router = APIRouter(prefix="/api/moodle", tags=["moodle"])

MAX_TOKEN_LENGTH = 512
NO_STORE_HEADERS = {"Cache-Control": "no-store"}


class ConnectRequest(BaseModel):
    """Request body containing the personal Moodle token to validate.

    SecretStr masks the value when the model is printed or represented.
    """

    token: SecretStr


@router.post("/connect", response_model=bool)
def connect_moodle(request: ConnectRequest, user: CurrentUser, response: Response) -> bool:
    """Check Moodle access for the authenticated PortLev user (AB#207).

    CurrentUser verifies the caller's Firebase identity before checking Moodle.
    The token is not saved yet. Task #219 must associate stored tokens with
    user.uid from this verified identity, never a caller-supplied user ID.
    A successful reply is the JSON boolean true; account details stay internal.
    """
    token = _validate_token(request.token)

    try:
        check_moodle_token(token)
    except MoodleConnectionError as exc:
        # The client supplies a fixed message rather than Moodle's raw response.
        raise HTTPException(exc.status_code, str(exc), headers=NO_STORE_HEADERS) from None
    # Do not cache the result of a personal token check.
    response.headers["Cache-Control"] = "no-store"
    return True


def _validate_token(submitted_token: SecretStr) -> str:
    """Trim copied whitespace and reject malformed tokens before contacting Moodle."""
    token = submitted_token.get_secret_value().strip()
    if (
        not token
        or len(token) > MAX_TOKEN_LENGTH
        or not token.isascii()
        or not token.isalnum()
    ):
        raise HTTPException(422, "יש להזין טוקן מודל תקין", headers=NO_STORE_HEADERS)
    return token

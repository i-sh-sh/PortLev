"""Moodle sync (Epic #63). Prefix: /api/moodle

Owners: אוראל + יהונתן
  #65 connect with personal token      #66 connection errors
  #76 secure token storage per user    #69 active-semester courses
  #71 import assignments               #72 submission status
Moodle is READ-ONLY: never write to the institution's Moodle.
"""
import base64
import binascii
from urllib.parse import unquote

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, SecretStr

from app.firebase import CurrentUser
from app.moodle_client import MoodleConnectionError, check_moodle_token
from app.moodle_token_store import (
    MoodleTokenStoreError,
    delete_moodle_token,
    load_moodle_token,
    save_moodle_selected_courses,
    save_moodle_token,
)

MAX_TOKEN_LENGTH = 512
MAX_MOBILE_LINK_LENGTH = 4096
MOBILE_TOKEN_PREFIX = "moodlemobile://token="
NO_STORE_HEADERS = {"Cache-Control": "no-store"}


class _MoodleRoute(APIRoute):
    """Do not echo credential-bearing inputs in FastAPI validation errors."""

    def get_route_handler(self):
        original_handler = super().get_route_handler()

        async def safe_handler(request: Request) -> Response:
            try:
                return await original_handler(request)
            except RequestValidationError:
                # Default validation errors can include raw nested inputs.
                # Never log the exception, its body, or its error details.
                raise HTTPException(
                    422, "קלט החיבור למודל אינו תקין", headers=NO_STORE_HEADERS
                ) from None

        return safe_handler


router = APIRouter(prefix="/api/moodle", tags=["moodle"], route_class=_MoodleRoute)


class ConnectRequest(BaseModel):
    """Request body containing a Moodle mobile login link or a raw token.

    SecretStr masks the value when the model is printed or represented.
    """

    token: SecretStr


@router.post("/connect", response_model=bool)
def connect_moodle(request: ConnectRequest, user: CurrentUser, response: Response) -> bool:
    """Validate and save Moodle access for the authenticated PortLev user.

    CurrentUser verifies the caller's Firebase identity before checking Moodle.
    Store only a validated token, owned by the verified Firebase identity.
    A failed validation leaves any previously stored credential unchanged.
    A successful reply is the JSON boolean true; account details stay internal.
    """
    token = _validate_token(request.token)

    try:
        check_moodle_token(token)
        save_moodle_token(user, SecretStr(token))
    except (MoodleConnectionError, MoodleTokenStoreError) as exc:
        # The client supplies a fixed message rather than Moodle's raw response.
        raise HTTPException(exc.status_code, str(exc), headers=NO_STORE_HEADERS) from None
    # Do not cache the result of a personal token check.
    response.headers["Cache-Control"] = "no-store"
    return True


@router.delete("/connection", status_code=204)
def disconnect_moodle(user: CurrentUser) -> Response:
    """Remove only the caller's Moodle connection; keep their PortLev account."""
    try:
        delete_moodle_token(user)
    except MoodleTokenStoreError as exc:
        raise HTTPException(exc.status_code, str(exc), headers=NO_STORE_HEADERS) from None
    return Response(status_code=204, headers=NO_STORE_HEADERS)


def _validate_token(submitted_token: SecretStr) -> str:
    """Extract a mobile-link token, then validate it before contacting Moodle."""
    token = submitted_token.get_secret_value().strip()
    if token.lower().startswith(MOBILE_TOKEN_PREFIX):
        token = _extract_mobile_token(token)
    if (
        not token
        or len(token) > MAX_TOKEN_LENGTH
        or not token.isascii()
        or not token.isalnum()
    ):
        raise HTTPException(422, "יש להזין טוקן מודל תקין", headers=NO_STORE_HEADERS)
    return token


def _extract_mobile_token(link: str) -> str:
    """Read site-signature:::token[:::private-token] from the Base64 payload.

    The signature and optional private token are discarded. Decoding is not
    authentication: the extracted token must still be checked against Moodle.
    Never follow the supplied link or use its contents as a destination URL.
    """
    try:
        if len(link) > MAX_MOBILE_LINK_LENGTH:
            raise ValueError("Mobile link too long")
        encoded_payload = unquote(link[len(MOBILE_TOKEN_PREFIX):], errors="strict")
        decoded_payload = base64.b64decode(encoded_payload, validate=True).decode("utf-8")
        fields = decoded_payload.split(":::")
        if len(fields) not in (2, 3) or not fields[0] or not fields[1]:
            raise ValueError("Invalid mobile link structure")
        return fields[1]
    except (ValueError, UnicodeError, binascii.Error):
        raise HTTPException(
            422, "קישור החיבור למודל אינו תקין", headers=NO_STORE_HEADERS
        ) from None

# Course preview reuses the existing credential store after Moodle validation.
from pydantic import Field
from app.moodle_import import courses as list_courses, import_assignments


class ImportRequest(BaseModel):
    token: SecretStr | None = None
    course_ids: list[int] = Field(min_length=1, max_length=100)


@router.post('/courses')
def preview_courses(request: ConnectRequest, user: CurrentUser, response: Response):
    response.headers['Cache-Control'] = 'no-store'
    try:
        token = _validate_token(request.token)
        courses = list_courses(token)
        save_moodle_token(user, SecretStr(token))
        return courses
    except (MoodleConnectionError, MoodleTokenStoreError) as exc:
        raise HTTPException(exc.status_code, str(exc), headers=NO_STORE_HEADERS) from None


@router.post('/import')
def import_selected(request: ImportRequest, user: CurrentUser, response: Response):
    response.headers['Cache-Control'] = 'no-store'
    try:
        token = (_validate_token(request.token) if request.token is not None
                 else load_moodle_token(user).get_secret_value())
        result = import_assignments(token, request.course_ids)
        save_moodle_selected_courses(user, result['courses'])
        return result
    except (MoodleConnectionError, MoodleTokenStoreError) as exc:
        raise HTTPException(exc.status_code, str(exc), headers=NO_STORE_HEADERS) from None

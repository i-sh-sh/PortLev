"""Check a personal Moodle token using the site's read-only account API (AB#207).

The router handles PortLev authentication and input validation. This module sends
the Moodle request and returns only the verified Moodle user ID. Upstream error
messages are replaced with fixed messages before reaching the router.
"""
import json
import ssl
import urllib.error
import urllib.parse
import urllib.request

# A fixed destination keeps callers from choosing where their token is sent.
MOODLE_ENDPOINT = "https://moodle.jct.ac.il/webservice/rest/server.php"
REQUEST_TIMEOUT = 20
MAX_RESPONSE_BYTES = 2_000_000
ACCESS_DENIED_CODES = (
    "invalidtoken",
    "accessexception",
    "accessdenied",
    "nopermissions",
)


class MoodleConnectionError(Exception):
    """Carry a safe message and the HTTP status the router should return.

    400 means Moodle rejected access, 502 means an upstream/network failure,
    and 504 means the request timed out.
    """

    def __init__(self, status_code: int, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Reject HTTP redirects so credentials stay at the configured endpoint."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Never forward the credential-bearing request to another location.
        return None


def check_moodle_token(token: str) -> int:
    """Validate a token against Moodle and return its positive integer user ID.

    Args:
        token: A non-empty Moodle token already validated by the router.

    Raises:
        MoodleConnectionError: Access was rejected, the request failed, or the
            response could not be interpreted as valid account information.
    """
    request = _build_site_info_request(token)
    response_body = _send_request(request)
    site_info = _parse_site_info(response_body)
    return _get_user_id(site_info)


def _build_site_info_request(token: str) -> urllib.request.Request:
    """Build the account-info request with the token in the POST body."""
    form_fields = {
        "wstoken": token,
        "wsfunction": "core_webservice_get_site_info",
        "moodlewsrestformat": "json",
    }
    encoded_body = urllib.parse.urlencode(form_fields).encode("utf-8")
    return urllib.request.Request(
        MOODLE_ENDPOINT,
        data=encoded_body,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        },
        method="POST",
    )


def _send_request(request: urllib.request.Request, *, timeout=REQUEST_TIMEOUT, attempts=3) -> bytes:
    """Retry only transient transport failures for these read-only API calls.

    JCT intermittently closes TLS connections before replying. Rebuild the
    connection on each attempt; rejected tokens and certificate errors are final.
    """
    for attempt in range(1, attempts + 1):
        try:
            return _send_request_once(request, timeout)
        except MoodleConnectionError as exc:
            if not exc.retryable or attempt == attempts:
                raise


def _send_request_once(request: urllib.request.Request, timeout: float) -> bytes:
    """Read a bounded response and translate network failures into safe errors."""
    opener = urllib.request.build_opener(NoRedirect())
    try:
        with opener.open(request, timeout=timeout) as response:
            # Read one extra byte to detect oversized replies without loading
            # the entire response into memory.
            return response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        code = exc.code
        exc.close()
        if code in (401, 403):
            raise MoodleConnectionError(400, "מודל דחה את החיבור. בדקו את הטוקן וההרשאות") from None
        raise MoodleConnectionError(502, "לא ניתן להשלים את הבדיקה מול מודל") from None
    except TimeoutError:
        raise MoodleConnectionError(504, "תם זמן ההמתנה לתשובת מודל", retryable=True) from None
    except urllib.error.URLError as exc:
        # urllib can wrap a socket timeout inside a URLError.
        if isinstance(exc.reason, TimeoutError):
            raise MoodleConnectionError(504, "תם זמן ההמתנה לתשובת מודל", retryable=True) from None
        if isinstance(exc.reason, ssl.SSLCertVerificationError):
            raise MoodleConnectionError(502, "לא ניתן לאמת את תעודת האבטחה של שרת Moodle") from None
        transient = isinstance(exc.reason, (ssl.SSLEOFError, ConnectionError))
        raise MoodleConnectionError(502, "לא ניתן להתחבר לשרת מודל", retryable=transient) from None
    except OSError as exc:
        transient = isinstance(exc, (ssl.SSLEOFError, ConnectionError))
        raise MoodleConnectionError(502, "התקשורת עם מודל נכשלה", retryable=transient) from None


def _parse_site_info(response_body: bytes) -> dict:
    """Decode a JSON object and reject Moodle API errors, even with HTTP 200."""
    if len(response_body) > MAX_RESPONSE_BYTES:
        raise MoodleConnectionError(502, "התקבלה תשובה גדולה מדי מ־מודל")
    try:
        site_info = json.loads(response_body)
    except (ValueError, UnicodeError):
        raise MoodleConnectionError(502, "התקבלה תשובה לא תקינה מ־מודל") from None
    if not isinstance(site_info, dict):
        raise MoodleConnectionError(502, "התקבלה תשובה לא צפויה מ־מודל")
    if "exception" in site_info or "errorcode" in site_info:
        # Moodle can report API errors inside an HTTP 200 JSON response.
        if site_info.get("errorcode") in ACCESS_DENIED_CODES:
            raise MoodleConnectionError(400, "מודל דחה את החיבור. בדקו את הטוקן וההרשאות")
        raise MoodleConnectionError(502, "מודל לא הצליח לבצע את בדיקת החיבור")
    return site_info


def _get_user_id(site_info: dict) -> int:
    """Require a positive integer account ID in a successful Moodle reply."""
    user_id = site_info.get("userid")
    
    if type(user_id) is not int or user_id <= 0:
        raise MoodleConnectionError(502, "תשובת מודל אינה מכילה מזהה משתמש תקין")
    return user_id

"""Shared server-side AI client for PortLev services (AB#273).

Provides a single interface for text, image/PDF, and structured JSON requests
backed by Google Gemini, plus a built-in mock provider for local development
and automated tests without an API key.

API keys are read only from environment variables, sent only via HTTP header,
never placed in URLs, never forwarded across redirects, and never exposed in
exceptions or string representations. The fallback for a slow or failing
provider is in ai_fallback.py (AB#214).
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
import http.client
import json
import os
import re
import ssl
import time
from typing import Any
import urllib.error
import urllib.request

DEFAULT_PROVIDER = "gemini"
DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_TIMEOUT_SECONDS = 20.0
MAX_RESPONSE_BYTES = 2_000_000
MAX_ATTACHMENT_BYTES = 10_000_000

SUPPORTED_PROVIDERS = frozenset({"gemini", "mock"})
SUPPORTED_ATTACHMENT_TYPES = frozenset({
    "image/png",
    "image/jpeg",
    "image/webp",
    "application/pdf",
})
_MODEL_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")


class AIClientError(Exception):
    """Carry a safe Hebrew error message and HTTP status without leaking secrets.

    400/422: caller input error; 429: upstream rate limit; 502: upstream/network
    failure; 503: missing/invalid configuration or rejected key; 504: timeout.
    """

    def __init__(self, status_code: int, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Reject HTTP redirects so the API key header is never sent elsewhere."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@dataclass(frozen=True)
class AIAttachment:
    """Binary image or PDF attachment for multimodal AI requests."""

    mime_type: str
    data: bytes

    def __post_init__(self) -> None:
        if self.mime_type not in SUPPORTED_ATTACHMENT_TYPES:
            raise AIClientError(422, "סוג הקובץ אינו נתמך לשליחה לשירות ה־AI")
        if not isinstance(self.data, (bytes, bytearray)) or len(self.data) == 0:
            raise AIClientError(422, "הקובץ המצורף ריק או אינו תקין")
        if len(self.data) > MAX_ATTACHMENT_BYTES:
            raise AIClientError(422, "הקובץ המצורף גדול מהמותר")


@dataclass(frozen=True)
class AIRequest:
    """Normalized request contract shared by all PortLev AI features."""

    prompt: str
    system_instruction: str | None = None
    attachments: tuple[AIAttachment, ...] = ()
    response_schema: dict[str, Any] | None = None
    model: str | None = None
    temperature: float | None = None
    max_output_tokens: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.prompt, str) or not self.prompt.strip():
            raise AIClientError(422, "יש להזין הנחיה תקינה לשירות ה־AI")
        if self.model is not None and not _MODEL_NAME_RE.fullmatch(self.model):
            raise AIClientError(422, "שם מודל ה־AI אינו תקין")
        if self.response_schema is not None and not isinstance(self.response_schema, dict):
            raise AIClientError(422, "סכמת התשובה המובנית אינה תקינה")
        if self.temperature is not None and not (0.0 <= self.temperature <= 2.0):
            raise AIClientError(422, "ערך הטמפרטורה של ה־AI אינו תקין")
        if self.max_output_tokens is not None and (
            type(self.max_output_tokens) is not int or self.max_output_tokens <= 0
        ):
            raise AIClientError(422, "מגבלת אורך התשובה אינה תקינה")


@dataclass(frozen=True)
class AIResponse:
    """Normalized response returned to feature routers/services."""

    text: str
    data: dict[str, Any] | list[Any] | None = None
    model: str = ""
    provider: str = ""
    is_mock: bool = False


@dataclass(frozen=True)
class AISettings:
    """Runtime AI configuration loaded from environment variables."""

    provider: str = DEFAULT_PROVIDER
    api_key: str = ""
    base_url: str = DEFAULT_BASE_URL
    text_model: str = DEFAULT_MODEL
    vision_model: str = DEFAULT_MODEL
    timeout: float = DEFAULT_TIMEOUT_SECONDS

    def __repr__(self) -> str:
        key_state = "***" if self.api_key else "<unset>"
        return (
            f"AISettings(provider={self.provider!r}, api_key={key_state}, "
            f"base_url={self.base_url!r}, text_model={self.text_model!r}, "
            f"vision_model={self.vision_model!r}, timeout={self.timeout!r})"
        )


def load_ai_settings() -> AISettings:
    """Load and validate AI settings from the current process environment."""
    provider = os.getenv("AI_PROVIDER", DEFAULT_PROVIDER).strip().lower() or DEFAULT_PROVIDER
    if provider not in SUPPORTED_PROVIDERS:
        raise AIClientError(503, "ספק ה־AI המוגדר בשרת אינו נתמך")

    base_url = (os.getenv("AI_BASE_URL", DEFAULT_BASE_URL).strip() or DEFAULT_BASE_URL).rstrip("/")
    if not base_url.startswith("https://"):
        raise AIClientError(503, "כתובת שירות ה־AI חייבת להשתמש ב־HTTPS")

    text_model = os.getenv("AI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    vision_model = os.getenv("AI_VISION_MODEL", text_model).strip() or text_model
    for model_name in (text_model, vision_model):
        if not _MODEL_NAME_RE.fullmatch(model_name):
            raise AIClientError(503, "הגדרת מודל ה־AI בשרת אינה תקינה")

    raw_timeout = os.getenv("AI_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT_SECONDS)).strip()
    try:
        timeout = float(raw_timeout)
        if timeout <= 0:
            raise ValueError
    except ValueError:
        raise AIClientError(503, "הגדרת זמן ההמתנה לשירות ה־AI אינה תקינה") from None

    api_key = (os.getenv("AI_API_KEY") or os.getenv("GEMINI_API_KEY") or "").strip()
    return AISettings(
        provider=provider,
        api_key=api_key,
        base_url=base_url,
        text_model=text_model,
        vision_model=vision_model,
        timeout=timeout,
    )


def generate(
    request: AIRequest,
    *,
    settings: AISettings | None = None,
    mock_response: str | dict[str, Any] | list[Any] | None = None,
) -> AIResponse:
    """Send a text, image/PDF, or structured JSON request to the configured AI provider."""
    cfg = settings or load_ai_settings()
    model = request.model or (cfg.vision_model if request.attachments else cfg.text_model)

    if cfg.provider == "mock":
        return _run_mock(request, model=model, mock_response=mock_response)

    if cfg.provider != "gemini":
        raise AIClientError(503, "ספק ה־AI המוגדר בשרת אינו נתמך")
    if not cfg.api_key:
        raise AIClientError(503, "מפתח הגישה לשירות ה־AI אינו מוגדר בשרת")

    http_request = _build_gemini_request(request, cfg=cfg, model=model)
    raw_body = _send_request(http_request, timeout=cfg.timeout)
    text = _extract_gemini_text(raw_body)
    data = _parse_structured_output(text) if request.response_schema is not None else None
    return AIResponse(text=text, data=data, model=model, provider="gemini", is_mock=False)


def generate_text(
    prompt: str,
    *,
    system_instruction: str | None = None,
    model: str | None = None,
    temperature: float | None = None,
    max_output_tokens: int | None = None,
    settings: AISettings | None = None,
    mock_response: str | None = None,
) -> AIResponse:
    """Convenience wrapper for plain-text AI prompts."""
    req = AIRequest(
        prompt=prompt,
        system_instruction=system_instruction,
        model=model,
        temperature=temperature,
        max_output_tokens=max_output_tokens,
    )
    return generate(req, settings=settings, mock_response=mock_response)


def generate_json(
    prompt: str,
    response_schema: dict[str, Any],
    *,
    system_instruction: str | None = None,
    attachments: tuple[AIAttachment, ...] | list[AIAttachment] = (),
    model: str | None = None,
    temperature: float | None = None,
    max_output_tokens: int | None = None,
    settings: AISettings | None = None,
    mock_response: dict[str, Any] | list[Any] | None = None,
) -> AIResponse:
    """Convenience wrapper for structured JSON responses (text or image/PDF)."""
    req = AIRequest(
        prompt=prompt,
        system_instruction=system_instruction,
        attachments=tuple(attachments),
        response_schema=response_schema,
        model=model,
        temperature=temperature,
        max_output_tokens=max_output_tokens,
    )
    return generate(req, settings=settings, mock_response=mock_response)


def _build_gemini_request(
    request: AIRequest,
    *,
    cfg: AISettings,
    model: str,
) -> urllib.request.Request:
    """Build a Gemini generateContent POST request with the API key in headers only."""
    parts: list[dict[str, Any]] = [{"text": request.prompt}]
    for attachment in request.attachments:
        parts.append({
            "inlineData": {
                "mimeType": attachment.mime_type,
                "data": base64.b64encode(attachment.data).decode("ascii"),
            }
        })

    payload: dict[str, Any] = {"contents": [{"role": "user", "parts": parts}]}
    if request.system_instruction:
        payload["systemInstruction"] = {"parts": [{"text": request.system_instruction}]}

    gen_config: dict[str, Any] = {}
    if request.response_schema is not None:
        gen_config["responseMimeType"] = "application/json"
        gen_config["responseSchema"] = request.response_schema
    if request.temperature is not None:
        gen_config["temperature"] = request.temperature
    if request.max_output_tokens is not None:
        gen_config["maxOutputTokens"] = request.max_output_tokens
    if gen_config:
        payload["generationConfig"] = gen_config

    endpoint = f"{cfg.base_url}/models/{model}:generateContent"
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return urllib.request.Request(
        endpoint,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "x-goog-api-key": cfg.api_key,
        },
        method="POST",
    )


def _send_request(request: urllib.request.Request, *, timeout: float) -> bytes:
    """Send a bounded HTTPS request and map upstream errors to safe Hebrew messages."""
    opener = urllib.request.build_opener(NoRedirect())
    try:
        with opener.open(request, timeout=timeout) as response:
            # The socket timeout limits each read, so a slow trickle needs a limit of its own.
            deadline = time.monotonic() + timeout
            body = b""
            while len(body) <= MAX_RESPONSE_BYTES and (chunk := response.read1(65536)):
                body += chunk
                if time.monotonic() > deadline:
                    raise TimeoutError
            return body
    except urllib.error.HTTPError as exc:
        code = exc.code
        exc.close()
        if code in (401, 403):
            raise AIClientError(503, "שירות ה־AI דחה את ההזדהות מהשרת") from None
        if code == 429:
            raise AIClientError(429, "שירות ה־AI עמוס כרגע. נסו שוב בעוד רגע", retryable=True) from None
        if code == 400:
            raise AIClientError(400, "הבקשה לשירות ה־AI לא הייתה תקינה") from None
        retryable = code >= 500
        raise AIClientError(502, "שירות ה־AI לא הצליח להשלים את הבקשה", retryable=retryable) from None
    except TimeoutError:
        raise AIClientError(504, "תם זמן ההמתנה לתשובת שירות ה־AI", retryable=True) from None
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise AIClientError(504, "תם זמן ההמתנה לתשובת שירות ה־AI", retryable=True) from None
        if isinstance(exc.reason, ssl.SSLCertVerificationError):
            raise AIClientError(502, "לא ניתן לאמת את תעודת האבטחה של שירות ה־AI") from None
        raise AIClientError(502, "לא ניתן להתחבר לשירות ה־AI", retryable=True) from None
    except (OSError, http.client.HTTPException):
        raise AIClientError(502, "התקשורת עם שירות ה־AI נכשלה", retryable=True) from None


def _extract_gemini_text(raw_body: bytes) -> str:
    """Parse Gemini JSON response and concatenate text parts from the first candidate."""
    if len(raw_body) > MAX_RESPONSE_BYTES:
        raise AIClientError(502, "התקבלה תשובה גדולה מדי משירות ה־AI")
    try:
        payload = json.loads(raw_body)
    except (ValueError, UnicodeError):
        raise AIClientError(502, "התקבלה תשובה לא תקינה משירות ה־AI") from None
    if not isinstance(payload, dict):
        raise AIClientError(502, "התקבלה תשובה לא צפויה משירות ה־AI")

    candidates = payload.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise AIClientError(502, "שירות ה־AI לא החזיר תשובה")

    content = candidates[0].get("content") if isinstance(candidates[0], dict) else None
    parts = content.get("parts") if isinstance(content, dict) else None
    if not isinstance(parts, list):
        raise AIClientError(502, "תשובת שירות ה־AI חסרה תוכן")

    texts = [p["text"] for p in parts if isinstance(p, dict) and isinstance(p.get("text"), str)]
    combined = "".join(texts).strip()
    if not combined:
        raise AIClientError(502, "שירות ה־AI החזיר תשובה ריקה")
    return combined


def _parse_structured_output(text: str) -> dict[str, Any] | list[Any]:
    """Decode structured JSON output from the model response."""
    try:
        parsed = json.loads(text)
    except ValueError:
        raise AIClientError(502, "שירות ה־AI לא החזיר JSON מובנה תקין") from None
    if not isinstance(parsed, (dict, list)):
        raise AIClientError(502, "תשובת ה־JSON משירות ה־AI אינה במבנה צפוי")
    return parsed


def _run_mock(
    request: AIRequest,
    *,
    model: str,
    mock_response: str | dict[str, Any] | list[Any] | None,
) -> AIResponse:
    """Return a deterministic mock reply for key-free local development and tests."""
    if request.response_schema is not None:
        if isinstance(mock_response, (dict, list)):
            data = mock_response
        elif isinstance(mock_response, str):
            data = _parse_structured_output(mock_response)
        else:
            data = _synthesize_from_schema(request.response_schema)
        return AIResponse(
            text=json.dumps(data, ensure_ascii=False),
            data=data,
            model=f"mock:{model}",
            provider="mock",
            is_mock=True,
        )

    if isinstance(mock_response, str):
        text = mock_response
    elif request.attachments:
        mimes = ", ".join(a.mime_type for a in request.attachments)
        text = f"[MOCK] התקבלו {len(request.attachments)} קבצים ({mimes}) עבור הבקשה."
    else:
        text = f"[MOCK] תשובת פיתוח עבור: {request.prompt.strip()[:80]}"
    return AIResponse(text=text, data=None, model=f"mock:{model}", provider="mock", is_mock=True)


def _synthesize_from_schema(schema: dict[str, Any]) -> Any:
    """Create a minimal deterministic JSON value matching a simple JSON/OpenAPI schema."""
    if "enum" in schema and isinstance(schema["enum"], list) and schema["enum"]:
        return schema["enum"][0]

    raw_type = str(schema.get("type", "object")).lower()
    if raw_type == "object":
        props = schema.get("properties")
        if not isinstance(props, dict):
            return {}
        return {name: _synthesize_from_schema(sub) for name, sub in props.items() if isinstance(sub, dict)}
    if raw_type == "array":
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            return [_synthesize_from_schema(item_schema)]
        return []
    if raw_type == "integer":
        return 1
    if raw_type == "number":
        return 1.0
    if raw_type == "boolean":
        return True
    return "mock"

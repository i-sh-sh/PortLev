"""Manual smoke check for live text + image AI requests (AB#273).

Reads environment variables (or root .env if present) and sends:
1. A structured-JSON text prompt.
2. A tiny 1x1 PNG image prompt requesting structured JSON.

Never prints API keys or raw credentials.
Usage:
    python backend/scripts/verify_ai_live.py
"""
from __future__ import annotations

import base64
import os
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.ai_client import AIAttachment, generate_json, load_ai_settings  # noqa: E402

# Minimal valid 1x1 white PNG (67 bytes).
TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4//8/AAX+Av4N70a4AAAAAElFTkSuQmCC"
)


def _load_dotenv(env_path: Path) -> None:
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def main() -> None:
    _load_dotenv(ROOT / ".env")
    settings = load_ai_settings()
    print(f"Running AI smoke check with settings: {settings}")

    text_schema = {
        "type": "OBJECT",
        "properties": {
            "reply": {"type": "STRING"},
            "ok": {"type": "BOOLEAN"},
        },
        "required": ["reply", "ok"],
    }
    text_res = generate_json(
        "ענה בקצרה בעברית שהחיבור לשירות ה-AI תקין.",
        text_schema,
        settings=settings,
    )
    print(f"[TEXT] provider={text_res.provider} model={text_res.model} data={text_res.data}")

    image_schema = {
        "type": "OBJECT",
        "properties": {
            "received_image": {"type": "BOOLEAN"},
            "summary": {"type": "STRING"},
        },
        "required": ["received_image", "summary"],
    }
    image_res = generate_json(
        "אשר שהתמונה התקבלה ותאר אותה במילה אחת בעברית.",
        image_schema,
        attachments=[AIAttachment(mime_type="image/png", data=TINY_PNG)],
        settings=settings,
    )
    print(f"[IMAGE] provider={image_res.provider} model={image_res.model} data={image_res.data}")


if __name__ == "__main__":
    main()

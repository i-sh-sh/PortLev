"""Credential-free tests for the shared AI client (AB#273)."""
import base64
import io
import json
import os
import ssl
import unittest
import urllib.error
from unittest.mock import Mock, patch

from app import ai_client as ai

SAMPLE_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4//8/AAX+Av4N70a4AAAAAElFTkSuQmCC"
)


class AIClientSettingsTests(unittest.TestCase):
    def test_load_settings_defaults_and_repr_redacts_key(self):
        with patch.dict(os.environ, {"AI_API_KEY": "super-secret-key"}, clear=True):
            cfg = ai.load_ai_settings()
        self.assertEqual(cfg.provider, "gemini")
        self.assertEqual(cfg.text_model, "gemini-3.5-flash-lite")
        self.assertEqual(cfg.vision_model, "gemini-3.5-flash-lite")
        self.assertEqual(cfg.api_key, "super-secret-key")
        self.assertNotIn("super-secret-key", repr(cfg))
        self.assertIn("***", repr(cfg))

    def test_load_settings_supports_gemini_api_key_fallback(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "fallback-key", "AI_VISION_MODEL": "gemini-2.5-pro"}, clear=True):
            cfg = ai.load_ai_settings()
        self.assertEqual(cfg.api_key, "fallback-key")
        self.assertEqual(cfg.vision_model, "gemini-2.5-pro")

    def test_load_settings_rejects_invalid_configuration(self):
        invalid_envs = [
            {"AI_PROVIDER": "unknown"},
            {"AI_BASE_URL": "http://insecure.example"},
            {"AI_MODEL": "../bad/model"},
            {"AI_VISION_MODEL": "bad model"},
            {"AI_TIMEOUT_SECONDS": "0"},
            {"AI_TIMEOUT_SECONDS": "not-a-number"},
        ]
        for env in invalid_envs:
            with self.subTest(env=env):
                with patch.dict(os.environ, env, clear=True):
                    with self.assertRaises(ai.AIClientError) as caught:
                        ai.load_ai_settings()
                self.assertEqual(caught.exception.status_code, 503)


class AIClientMockModeTests(unittest.TestCase):
    def setUp(self):
        self.mock_cfg = ai.AISettings(provider="mock", api_key="")

    def test_mock_text_and_image_work_without_api_key(self):
        res = ai.generate_text("מה דחוף לי השבוע?", settings=self.mock_cfg)
        self.assertTrue(res.is_mock)
        self.assertEqual(res.provider, "mock")
        self.assertIn("[MOCK]", res.text)
        self.assertIsNone(res.data)

        img_req = ai.AIRequest(
            prompt="פענח תמונה",
            attachments=(ai.AIAttachment(mime_type="image/png", data=SAMPLE_PNG),),
        )
        img_res = ai.generate(img_req, settings=self.mock_cfg)
        self.assertTrue(img_res.is_mock)
        self.assertIn("image/png", img_res.text)

    def test_mock_structured_json_synthesizes_schema_and_supports_override(self):
        schema = {
            "type": "OBJECT",
            "properties": {
                "lessons": {
                    "type": "ARRAY",
                    "items": {
                        "type": "OBJECT",
                        "properties": {
                            "course": {"type": "STRING"},
                            "day": {"type": "STRING", "enum": ["ראשון", "שני"]},
                            "hours": {"type": "INTEGER"},
                            "confirmed": {"type": "BOOLEAN"},
                        },
                    },
                }
            },
        }
        res = ai.generate_json("חלץ שיעורים", schema, settings=self.mock_cfg)
        self.assertTrue(res.is_mock)
        self.assertIsInstance(res.data, dict)
        self.assertEqual(res.data["lessons"][0]["day"], "ראשון")
        self.assertEqual(res.data["lessons"][0]["hours"], 1)
        self.assertIs(res.data["lessons"][0]["confirmed"], True)
        self.assertEqual(json.loads(res.text), res.data)

        override = {"lessons": [{"course": "מבני נתונים", "day": "שני"}]}
        custom = ai.generate_json("חלץ", schema, settings=self.mock_cfg, mock_response=override)
        self.assertEqual(custom.data, override)


class AIClientGeminiTests(unittest.TestCase):
    def setUp(self):
        self.cfg = ai.AISettings(
            provider="gemini",
            api_key="secret-gemini-key",
            base_url="https://generativelanguage.googleapis.com/v1beta",
            text_model="gemini-3.5-flash-lite",
            vision_model="gemini-2.5-pro",
            timeout=15.0,
        )
        self.patch = patch.object(ai.urllib.request, "build_opener")
        self.factory = self.patch.start()
        self.addCleanup(self.patch.stop)
        self.opener = self.factory.return_value

    def reply_text(self, text: str):
        body = {"candidates": [{"content": {"parts": [{"text": text}]}}]}
        self.opener.open.return_value = io.BytesIO(json.dumps(body).encode("utf-8"))

    def test_text_request_sends_key_in_header_only_and_uses_no_redirect(self):
        self.reply_text("תשובה בעברית")
        res = ai.generate_text(
            "מה לעשות קודם?",
            system_instruction="ענה בקצרה",
            temperature=0.2,
            max_output_tokens=256,
            settings=self.cfg,
        )
        self.assertEqual(res.text, "תשובה בעברית")
        self.assertEqual(res.model, "gemini-3.5-flash-lite")
        self.assertFalse(res.is_mock)

        request = self.opener.open.call_args.args[0]
        self.assertEqual(
            request.full_url,
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent",
        )
        self.assertNotIn("secret-gemini-key", request.full_url)
        self.assertEqual(request.get_header("X-goog-api-key"), "secret-gemini-key")
        self.assertEqual(self.opener.open.call_args.kwargs["timeout"], 15.0)
        self.assertIsInstance(self.factory.call_args.args[0], ai.NoRedirect)

        sent = json.loads(request.data.decode("utf-8"))
        self.assertEqual(sent["systemInstruction"]["parts"][0]["text"], "ענה בקצרה")
        self.assertEqual(sent["generationConfig"]["temperature"], 0.2)
        self.assertEqual(sent["generationConfig"]["maxOutputTokens"], 256)

    def test_multimodal_structured_json_uses_vision_model_and_parses_data(self):
        self.reply_text(json.dumps({"lessons": [{"course": "אלגוריתמים"}]}))
        schema = {"type": "OBJECT", "properties": {"lessons": {"type": "ARRAY"}}}
        res = ai.generate_json(
            "פענח מערכת",
            schema,
            attachments=[ai.AIAttachment(mime_type="image/png", data=SAMPLE_PNG)],
            settings=self.cfg,
        )
        self.assertEqual(res.model, "gemini-2.5-pro")
        self.assertEqual(res.data, {"lessons": [{"course": "אלגוריתמים"}]})

        request = self.opener.open.call_args.args[0]
        self.assertIn("/models/gemini-2.5-pro:generateContent", request.full_url)
        sent = json.loads(request.data.decode("utf-8"))
        parts = sent["contents"][0]["parts"]
        self.assertEqual(parts[1]["inlineData"]["mimeType"], "image/png")
        self.assertEqual(base64.b64decode(parts[1]["inlineData"]["data"]), SAMPLE_PNG)
        self.assertEqual(sent["generationConfig"]["responseMimeType"], "application/json")
        self.assertEqual(sent["generationConfig"]["responseSchema"], schema)

    def test_missing_api_key_raises_503(self):
        cfg = ai.AISettings(provider="gemini", api_key="")
        with self.assertRaises(ai.AIClientError) as caught:
            ai.generate_text("שלום", settings=cfg)
        self.assertEqual(caught.exception.status_code, 503)

    def test_input_validation_rejects_bad_requests(self):
        with self.assertRaises(ai.AIClientError) as e1:
            ai.AIRequest(prompt="   ")
        self.assertEqual(e1.exception.status_code, 422)

        with self.assertRaises(ai.AIClientError) as e2:
            ai.AIAttachment(mime_type="text/plain", data=b"abc")
        self.assertEqual(e2.exception.status_code, 422)

        with self.assertRaises(ai.AIClientError) as e3:
            ai.AIAttachment(mime_type="image/png", data=b"")
        self.assertEqual(e3.exception.status_code, 422)

        with self.assertRaises(ai.AIClientError) as e4:
            ai.AIAttachment(mime_type="image/png", data=b"x" * (ai.MAX_ATTACHMENT_BYTES + 1))
        self.assertEqual(e4.exception.status_code, 422)

    def test_http_and_transport_errors_do_not_leak_secrets(self):
        for code, expected, retryable in [
            (400, 400, False),
            (401, 503, False),
            (403, 503, False),
            (429, 429, True),
            (500, 502, True),
            (302, 502, False),
        ]:
            with self.subTest(http_code=code):
                self.opener.open.side_effect = urllib.error.HTTPError(
                    self.cfg.base_url, code, "secret-gemini-key", {}, io.BytesIO(b"secret-gemini-key")
                )
                with self.assertRaises(ai.AIClientError) as caught:
                    ai.generate_text("בדיקה", settings=self.cfg)
                self.assertEqual(caught.exception.status_code, expected)
                self.assertEqual(caught.exception.retryable, retryable)
                self.assertNotIn("secret-gemini-key", str(caught.exception))

        transport_cases = [
            (TimeoutError("secret-gemini-key"), 504, True),
            (urllib.error.URLError(TimeoutError("secret-gemini-key")), 504, True),
            (urllib.error.URLError(ssl.SSLCertVerificationError("secret-gemini-key")), 502, False),
            (urllib.error.URLError("secret-gemini-key"), 502, True),
            (OSError("secret-gemini-key"), 502, True),
        ]
        for err, expected, retryable in transport_cases:
            with self.subTest(err=type(err).__name__):
                self.opener.open.side_effect = err
                with self.assertRaises(ai.AIClientError) as caught:
                    ai.generate_text("בדיקה", settings=self.cfg)
                self.assertEqual(caught.exception.status_code, expected)
                self.assertEqual(caught.exception.retryable, retryable)
                self.assertNotIn("secret-gemini-key", str(caught.exception))

        self.assertIsNone(ai.NoRedirect().redirect_request(Mock(), None, 307, "redirect", {}, "https://evil.example"))

    def test_malformed_and_invalid_json_responses_raise_502(self):
        for raw in [
            b"<html>secret</html>",
            b"{}",
            json.dumps({"candidates": []}).encode(),
            json.dumps({"candidates": [{"content": {"parts": []}}]}).encode(),
            b" " * (ai.MAX_RESPONSE_BYTES + 1),
        ]:
            self.opener.open.return_value = io.BytesIO(raw)
            with self.assertRaises(ai.AIClientError) as caught:
                ai.generate_text("בדיקה", settings=self.cfg)
            self.assertEqual(caught.exception.status_code, 502)

        self.reply_text("not valid json")
        with self.assertRaises(ai.AIClientError) as caught:
            ai.generate_json("בדיקה", {"type": "OBJECT"}, settings=self.cfg)
        self.assertEqual(caught.exception.status_code, 502)


if __name__ == "__main__":
    unittest.main()

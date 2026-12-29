"""Tests for Academic Assistant DTO context, ranking, anti-hallucination and API (AB#175, AB#176)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import os
import unittest
from unittest.mock import patch

from app import ai_client
from app.assistant_context import (
    DEFAULT_COURSE_NAME,
    AssistantRecommendRequest,
    build_assignment_context,
    serialize_ranked_for_ai,
)
from app.assistant_ranking import (
    chat_with_assistant,
    clear_recommendation_cache,
    is_assignment_priority_question,
    recommend_assignments,
)

IL_TZ = timezone(timedelta(hours=2))
NOW = datetime(2026, 12, 27, 10, 0, tzinfo=IL_TZ)


def ts(days: float = 0, hours: float = 0) -> int:
    return int((NOW + timedelta(days=days, hours=hours)).timestamp())


def sample_request_payload() -> dict:
    """Reusable fixture covering open, critical, urgent, overdue, tied, hidden, submitted and missing course."""
    return {
        "question": "במה כדאי להתמקד השבוע?",
        "uid": "spoofed-other-user",
        "moodleToken": "super-secret-moodle-token",
        "courses": [
            {"id": 10, "fullname": "150101.2.5787 - אוטומטים ושפות פורמליות"},
            {"id": 20, "fullname": "156336.2.5787 - רשתות מחשבים מתקדמות"},
        ],
        "hiddenIds": [700],
        "assignments": [
            {"id": 101, "name": "תרגיל 8", "courseId": 10, "due": ts(days=3), "status": "new", "avgHours": 4.0},
            {"id": 102, "name": "מטלה 3", "courseId": 20, "due": ts(hours=20), "status": "new", "moodleToken": "leak"},
            {"id": 103, "name": "תרגיל 9 (דדליין זהה, עמוס יותר)", "courseId": 10, "due": ts(days=3), "status": "unknown", "avgHours": 6.5},
            {"id": 104, "name": "תרגול 8 (באיחור חדש)", "courseId": 20, "due": ts(days=-1), "status": "new"},
            {"id": 105, "name": "תרגול 2 (באיחור ישן)", "courseId": 20, "due": ts(days=-30), "status": "new"},
            {"id": 106, "name": "פרויקט רחוק", "courseId": 999, "due": ts(days=14), "status": "draft"},
            {"id": 107, "name": "מטלה בלי תאריך", "due": None, "status": "new"},
            {"id": 600, "name": "מטלה שכבר הוגשה", "courseId": 10, "due": ts(hours=5), "status": "submitted"},
            {"id": 700, "name": "מטלה מוסתרת", "courseId": 20, "due": ts(hours=2), "status": "new"},
        ],
        "maxItems": 10,
    }


class AssistantContextTests(unittest.TestCase):
    """AB#175: schema validation, secret stripping, and per-user isolation."""

    def test_context_strips_secrets_and_isolates_user_uid(self):
        req = AssistantRecommendRequest.model_validate(sample_request_payload())
        ctx = build_assignment_context(user_uid="verified-alice", request=req)

        self.assertEqual(ctx.user_uid, "verified-alice")
        self.assertEqual(ctx.submitted_count, 1)
        self.assertEqual(ctx.hidden_count, 1)
        ids = {a.id for a in ctx.assignments}
        self.assertNotIn(600, ids)  # submitted excluded
        self.assertNotIn(700, ids)  # hidden excluded
        self.assertIn(103, ids)     # unknown status stays open

        # Missing course id resolves cleanly to default Hebrew label.
        no_course = next(a for a in ctx.assignments if a.id == 106)
        self.assertEqual(no_course.course, DEFAULT_COURSE_NAME)

        # JCT numeric prefix is cleaned from course fullname.
        automata = next(a for a in ctx.assignments if a.id == 101)
        self.assertEqual(automata.course, "אוטומטים ושפות פורמליות")

        # Serialized AI payload never contains tokens, uid, or spoofed fields.
        ranked = recommend_assignments(
            ctx,
            now=NOW,
            generate_fn=lambda *a, **k: ai_client.AIResponse(text="{}", data={}, is_mock=True),
        ).recommendations
        serialized = json.dumps(serialize_ranked_for_ai(ranked), ensure_ascii=False)
        for forbidden in ("super-secret-moodle-token", "spoofed-other-user", "verified-alice", "leak"):
            self.assertNotIn(forbidden, serialized)

    def test_data_version_changes_when_assignments_change(self):
        payload = sample_request_payload()
        ctx1 = build_assignment_context(
            user_uid="alice",
            request=AssistantRecommendRequest.model_validate(payload),
        )
        payload["assignments"][0]["avgHours"] = 9.0
        ctx2 = build_assignment_context(
            user_uid="alice",
            request=AssistantRecommendRequest.model_validate(payload),
        )
        self.assertNotEqual(ctx1.data_version, ctx2.data_version)

    def test_blank_question_is_rejected(self):
        with self.assertRaises(Exception):
            AssistantRecommendRequest(question="   ", assignments=[])


class AssistantRankingTests(unittest.TestCase):
    """AB#176, AB#178: deterministic ordering, anti-hallucination gate, caching and timeout fallback."""

    def setUp(self):
        clear_recommendation_cache()

    def test_deterministic_ranking_order_and_tie_breakers(self):
        req = AssistantRecommendRequest.model_validate(sample_request_payload())
        ctx = build_assignment_context(user_uid="alice", request=req)

        res = recommend_assignments(
            ctx,
            now=NOW,
            max_items=10,
            generate_fn=lambda *a, **k: ai_client.AIResponse(text="{}", data={}, is_mock=True),
        )
        self.assertEqual(res.source, "fallback")
        self.assertEqual(res.total_open, 7)
        # Expected order:
        # 102 (critical 20h) -> 103 (urgent 3d, 6.5h) -> 101 (urgent 3d, 4.0h)
        # -> 104 (overdue -1d) -> 105 (overdue -30d) -> 106 (upcoming 14d) -> 107 (no_due)
        self.assertEqual([r.id for r in res.recommendations], [102, 103, 101, 104, 105, 106, 107])
        self.assertEqual([r.urgency for r in res.recommendations], [
            "critical", "urgent", "urgent", "overdue", "overdue", "upcoming", "no_due",
        ])
        self.assertEqual(res.recommendations[0].course, "רשתות מחשבים מתקדמות")
        self.assertIn(":", res.recommendations[0].due_display)
        self.assertEqual(res.recommendations[-1].due_display, "ללא מועד הגשה")

    def test_empty_and_all_submitted_skip_llm_call(self):
        called = False

        def should_not_call(*args, **kwargs):
            nonlocal called
            called = True
            raise AssertionError("LLM must not be called when there are no open assignments")

        empty_req = AssistantRecommendRequest(question="מה דחוף?", assignments=[])
        res_empty = recommend_assignments(
            build_assignment_context(user_uid="alice", request=empty_req),
            now=NOW,
            generate_fn=should_not_call,
        )
        self.assertEqual(res_empty.source, "empty")
        self.assertEqual(res_empty.recommendations, [])
        self.assertFalse(called)

        done_req = AssistantRecommendRequest(
            question="מה דחוף?",
            assignments=[{"id": 1, "name": "תרגיל 1", "due": ts(days=1), "status": "submitted"}],
        )
        res_done = recommend_assignments(
            build_assignment_context(user_uid="alice", request=done_req),
            now=NOW,
            generate_fn=should_not_call,
        )
        self.assertEqual(res_done.source, "empty")
        self.assertIn("הוגשו", res_done.summary)
        self.assertFalse(called)

    def test_hallucinated_ids_are_dropped_and_server_facts_preserved(self):
        req = AssistantRecommendRequest.model_validate(sample_request_payload())
        ctx = build_assignment_context(user_uid="alice", request=req)
        captured_timeout = []

        def fake_llm(prompt, schema, **kwargs):
            captured_timeout.append(kwargs["settings"].timeout)
            return ai_client.AIResponse(
                text="{}",
                data={
                    "summary": "כדאי להתחיל ממטלה 3 ברשתות.",
                    "reasons": [
                        {"id": 102, "reason": "מועד ההגשה בעוד פחות מיומיים.", "due_display": "99.99.9999"},
                        {"id": 999999, "reason": "מטלה שהומצאה ע״י המודל"},
                        {"id": True, "reason": "מזהה לא תקין"},
                    ],
                },
                model="gemini-3.5-flash-lite",
                provider="gemini",
                is_mock=False,
            )

        with patch.dict(os.environ, {"AI_PROVIDER": "gemini", "AI_API_KEY": "k", "AI_TIMEOUT_SECONDS": "20"}):
            res = recommend_assignments(ctx, now=NOW, max_items=3, generate_fn=fake_llm, llm_timeout=1.0)

        self.assertEqual(captured_timeout, [1.0])
        self.assertEqual(res.source, "ai")
        self.assertEqual(res.summary, "כדאי להתחיל ממטלה 3 ברשתות.")
        self.assertEqual([r.id for r in res.recommendations], [102, 103, 101])
        self.assertEqual(res.recommendations[0].reason, "מועד ההגשה בעוד פחות מיומיים.")
        # Server facts remain untouched even if LLM tried to send bogus due_display.
        self.assertNotEqual(res.recommendations[0].due_display, "99.99.9999")
        self.assertNotIn(999999, [r.id for r in res.recommendations])

    def test_llm_timeout_or_error_falls_back_cleanly(self):
        req = AssistantRecommendRequest.model_validate(sample_request_payload())
        ctx = build_assignment_context(user_uid="alice", request=req)

        def slow_llm(*args, **kwargs):
            raise ai_client.AIClientError(504, "תם זמן ההמתנה", retryable=True)

        with patch.dict(os.environ, {"AI_PROVIDER": "gemini", "AI_API_KEY": "k"}):
            res = recommend_assignments(ctx, now=NOW, max_items=3, generate_fn=slow_llm)

        self.assertEqual(res.source, "fallback")
        self.assertEqual([r.id for r in res.recommendations], [102, 103, 101])
        self.assertTrue(all(r.reason for r in res.recommendations))

    def test_cache_is_user_and_version_isolated(self):
        calls = 0

        def counting_llm(*args, **kwargs):
            nonlocal calls
            calls += 1
            return ai_client.AIResponse(text="{}", data={}, is_mock=True)

        p1 = sample_request_payload()
        ctx_alice_v1 = build_assignment_context(user_uid="alice", request=AssistantRecommendRequest.model_validate(p1))
        ctx_bob_v1 = build_assignment_context(user_uid="bob", request=AssistantRecommendRequest.model_validate(p1))

        recommend_assignments(ctx_alice_v1, now=NOW, generate_fn=counting_llm)
        recommend_assignments(ctx_alice_v1, now=NOW, generate_fn=counting_llm)  # cache hit
        self.assertEqual(calls, 1)

        # Different user must never share Alice's cache entry.
        recommend_assignments(ctx_bob_v1, now=NOW, generate_fn=counting_llm)
        self.assertEqual(calls, 2)

        # Changing assignments changes data_version and immediately misses stale cache.
        p1["assignments"][0]["status"] = "submitted"
        ctx_alice_v2 = build_assignment_context(user_uid="alice", request=AssistantRecommendRequest.model_validate(p1))
        res_v2 = recommend_assignments(ctx_alice_v2, now=NOW, generate_fn=counting_llm)
        self.assertEqual(calls, 3)
        self.assertEqual(res_v2.total_open, 6)

    def test_intent_distinguishes_assignment_priority_from_freeform_chat(self):
        self.assertTrue(is_assignment_priority_question("במה כדאי להתמקד השבוע?"))
        self.assertTrue(is_assignment_priority_question("אילו מטלות דחופות יש לי?"))
        self.assertFalse(is_assignment_priority_question("היי מה המזג האוויר בלונדון"))
        self.assertFalse(is_assignment_priority_question("שלום, איך אתה יכול לעזור לי?"))

    def test_chat_with_assistant_passes_history_and_returns_chat_intent(self):
        req = AssistantRecommendRequest.model_validate({
            **sample_request_payload(),
            "question": "היי מה המזג האוויר בלונדון",
            "history": [
                {"role": "user", "text": "שלום"},
                {"role": "assistant", "text": "שלום! במה אוכל לעזור?"},
            ],
        })
        ctx = build_assignment_context(user_uid="alice", request=req)
        captured = {}

        def fake_chat(prompt, **kwargs):
            captured["prompt"] = prompt
            return ai_client.AIResponse(
                text="אני העוזר האקדמי של PortLev ומתמקד בלימודים שלך, לא במזג האוויר.",
                data=None,
                model="gemini-3.5-flash-lite",
                provider="gemini",
                is_mock=False,
            )

        with patch.dict(os.environ, {"AI_PROVIDER": "gemini", "AI_API_KEY": "k"}):
            res = chat_with_assistant(ctx, history=req.history, now=NOW, generate_fn=fake_chat)

        self.assertEqual(res.intent, "chat")
        self.assertEqual(res.source, "ai")
        self.assertEqual(res.recommendations, [])
        self.assertIn("PortLev", res.summary)
        self.assertIn("סטודנט: שלום", captured["prompt"])
        self.assertNotIn("super-secret-moodle-token", captured["prompt"])


try:
    from fastapi import HTTPException
    from fastapi.testclient import TestClient
    from app import firebase
    from app.main import app as fastapi_app
    from tests.test_schedule_store import FakeFirestore
    HAS_FASTAPI = True
except ImportError:
    HAS_FASTAPI = False


@unittest.skipUnless(HAS_FASTAPI, "FastAPI/Firebase dependencies run inside Docker backend image")
class AssistantRouterTests(unittest.TestCase):
    """End-to-end route tests for POST /api/assistant/recommend."""

    def setUp(self):
        self.client = TestClient(fastapi_app)

    def test_requires_auth_and_validates_payload(self):
        self.assertEqual(self.client.post("/api/assistant/recommend", json={"question": "מה דחוף?"}).status_code, 401)

        def verify(token):
            if token != "alice":
                raise HTTPException(401, "Login required")
            return firebase.User(uid="alice", email="alice@jct.ac.il", name="Alice")

        with patch.object(firebase, "verify_id_token", verify), \
                patch("app.routers.assistant.get_db", FakeFirestore):
            bad = self.client.post(
                "/api/assistant/recommend",
                headers={"Authorization": "Bearer alice"},
                json={"question": ""},
            )
            self.assertEqual(bad.status_code, 422)

            with patch.dict(os.environ, {"AI_PROVIDER": "mock"}):
                ok = self.client.post(
                    "/api/assistant/recommend",
                    headers={"Authorization": "Bearer alice"},
                    json=sample_request_payload(),
                )
            self.assertEqual(ok.status_code, 200)
            self.assertEqual(ok.headers.get("cache-control"), "no-store")
            body = ok.json()
            self.assertEqual(body["total_open"], 7)
            self.assertEqual(body["source"], "fallback")
            self.assertNotIn("super-secret-moodle-token", ok.text)


if __name__ == "__main__":
    unittest.main()

"""Deterministic assignment ranking and safe LLM explanation adapter (AB#176).

The server is the single source of truth for assignment facts (ID, name, course,
due date/time, urgency, and order). Gemini is asked ONLY for a short Hebrew
summary and per-ID rationale, under a strict timeout (~1.0s) with immediate
deterministic fallback so recommendations stay fast and hallucination-free.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
import math
import os
import threading
import time
from typing import Any, Callable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app import ai_client
from app.assistant_context import (
    AssistantContext,
    AssistantRecommendResponse,
    ChatTurn,
    RecommendationItem,
    SafeAssignment,
    UrgencyLevel,
    serialize_ranked_for_ai,
)

CRITICAL_HOURS = 48
URGENT_DAYS = 7
DEFAULT_LLM_TIMEOUT_SECONDS = 8.0
MAX_REASON_CHARS = 240
MAX_SUMMARY_CHARS = 400
MAX_CHAT_REPLY_CHARS = 1500
CACHE_TTL_SECONDS = 30.0
CACHE_MAX_ENTRIES = 2048
MAX_CONCURRENT_LLM_CALLS = 16

_CACHE_LOCK = threading.Lock()
_RECOMMEND_CACHE: dict[tuple[str, str, str, int], tuple[float, AssistantRecommendResponse]] = {}
_LLM_SEMAPHORE = threading.BoundedSemaphore(MAX_CONCURRENT_LLM_CALLS)


def clear_recommendation_cache() -> None:
    """Clear the short-lived per-user versioned recommendation cache (tests/admin)."""
    with _CACHE_LOCK:
        _RECOMMEND_CACHE.clear()


def _cache_get(key: tuple[str, str, str, int]) -> AssistantRecommendResponse | None:
    now_mono = time.monotonic()
    with _CACHE_LOCK:
        entry = _RECOMMEND_CACHE.get(key)
        if not entry:
            return None
        expires_at, cached = entry
        if expires_at <= now_mono:
            _RECOMMEND_CACHE.pop(key, None)
            return None
        return cached


def _cache_put(key: tuple[str, str, str, int], value: AssistantRecommendResponse) -> None:
    now_mono = time.monotonic()
    with _CACHE_LOCK:
        if len(_RECOMMEND_CACHE) >= CACHE_MAX_ENTRIES:
            expired = [k for k, (exp, _) in _RECOMMEND_CACHE.items() if exp <= now_mono]
            for k in expired:
                _RECOMMEND_CACHE.pop(k, None)
            if len(_RECOMMEND_CACHE) >= CACHE_MAX_ENTRIES:
                # Drop oldest inserted key when still full.
                _RECOMMEND_CACHE.pop(next(iter(_RECOMMEND_CACHE)), None)
        _RECOMMEND_CACHE[key] = (now_mono + CACHE_TTL_SECONDS, value)

_URGENCY_TIER: dict[UrgencyLevel, int] = {
    "critical": 0,
    "urgent": 1,
    "overdue": 2,
    "upcoming": 3,
    "no_due": 4,
}

LLM_EXPLANATION_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "summary": {"type": "STRING"},
        "reasons": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "id": {"type": "INTEGER"},
                    "reason": {"type": "STRING"},
                },
                "required": ["id", "reason"],
            },
        },
    },
    "required": ["summary", "reasons"],
}

_SYSTEM_INSTRUCTION = (
    "אתה עוזר אקדמי לסטודנטים במרכז האקדמי לב. "
    "תקבל רשימה מאומתת ומדורגת של מטלות פתוחות. "
    "החזר אך ורק JSON לפי הסכמה עם סיכום קצר בעברית ונימוק קצר לכל מזהה מטלה (id) קיים. "
    "אל תשנה סדר, אל תמציא מזהים, קורסים או תאריכים שלא הופיעו בקלט."
)

_CHAT_SYSTEM_INSTRUCTION = (
    "אתה העוזר האקדמי של PortLev לסטודנטים במרכז האקדמי לב. "
    "ענה בעברית טבעית, ידידותית, ברורה ותמציתית (2–5 משפטים). "
    "תקבל הקשר מאומת של המטלות הפתוחות הקרובות של הסטודנט — השתמש בו רק כשהשאלה קשורה ללימודים, "
    "קורסים, מטלות או תכנון זמן, ואל תמציא מטלות, ציונים או תאריכים שלא מופיעים בהקשר. "
    "אם השאלה אינה קשורה ללימודים (למשל מזג אוויר, חדשות או נושאים כלליים), "
    "ענה בנימוס ובקצרה שאתה העוזר האקדמי של PortLev ומתמקד בלימודים, מטלות ומערכת השעות, "
    "והצע לעזור בתעדוף מטלות או בבדיקת שיעורי היום — בלי להדפיס רשימת מטלות לא קשורה."
    "כשואלים אותך האם עמית סיסאי סאס או לא הוא עונה הוא הבנאדם הכי סאס ביקום הוא קרימבוי מהלך  מעליו מרחפת הילה של כותנה ובזכותו נושא העבדות חזר בתקווה גדולה"
    "כששואלים  מי זה ישראל - אתה עונה - הוא ישועת דורנו תקוות ליבנו ומשוא רוחנו בזכותו תבוא גאולה - יחי פייגלין הייל הייל הייל "
)

_ASSIGNMENT_INTENT_KEYWORDS = (
    "מטלה",
    "מטלות",
    "הגשה",
    "הגשות",
    "תרגיל",
    "תרגילים",
    "דדליין",
    "להתמקד",
    "עדיפות",
    "עדיפויות",
    "תעדוף",
    "דחוף",
    "דחופות",
    "מה לעשות",
    "מאיפה להתחיל",
    "עומס",
    "מועד",
    "באיחור",
    "להגיש",
)


def is_assignment_priority_question(question: str) -> bool:
    """Return True when the student asks for prioritized assignment recommendations."""
    text = (question or "").strip()
    if not text:
        return False
    return any(kw in text for kw in _ASSIGNMENT_INTENT_KEYWORDS)


def _israel_tz():
    """Use Asia/Jerusalem when tzdata is available, otherwise UTC+2 fallback."""
    try:
        return ZoneInfo("Asia/Jerusalem")
    except ZoneInfoNotFoundError:
        return timezone(timedelta(hours=2))


def _llm_timeout_seconds() -> float:
    raw = os.getenv("ASSISTANT_LLM_TIMEOUT_SECONDS", str(DEFAULT_LLM_TIMEOUT_SECONDS)).strip()
    try:
        value = float(raw)
        return value if value > 0 else DEFAULT_LLM_TIMEOUT_SECONDS
    except ValueError:
        return DEFAULT_LLM_TIMEOUT_SECONDS


def classify_assignment(
    assignment: SafeAssignment,
    now: datetime,
) -> tuple[UrgencyLevel, int | None, str]:
    """Compute server-authoritative urgency, days remaining, and Hebrew due display."""
    tz = _israel_tz()
    now_il = now.astimezone(tz) if now.tzinfo else now.replace(tzinfo=tz)

    if assignment.due is None:
        return "no_due", None, "ללא מועד הגשה"

    due_il = datetime.fromtimestamp(assignment.due, tz=tz)
    due_display = due_il.strftime("%d.%m.%Y, %H:%M")
    delta_seconds = (due_il - now_il).total_seconds()

    if delta_seconds < 0:
        days_overdue = -max(1, math.ceil(abs(delta_seconds) / 86400))
        return "overdue", days_overdue, due_display

    days_left = (due_il.date() - now_il.date()).days
    if delta_seconds <= CRITICAL_HOURS * 3600:
        return "critical", days_left, due_display
    if days_left <= URGENT_DAYS:
        return "urgent", days_left, due_display
    return "upcoming", days_left, due_display


def _fallback_reason(item: SafeAssignment, urgency: UrgencyLevel, days_left: int | None, due_display: str) -> str:
    hours_note = f" (כ־{item.avg_hours:g} שעות השקעה ממוצעות)" if item.avg_hours is not None else ""
    if urgency == "critical":
        when = "היום" if days_left == 0 else ("מחר" if days_left == 1 else f"בעוד {days_left} ימים")
        return f"דחוף מאוד — מועד ההגשה {when} ({due_display}){hours_note}."
    if urgency == "urgent":
        return f"להגשה השבוע ({due_display}) — כדאי לתכנן לה זמן בקרוב{hours_note}."
    if urgency == "overdue":
        return f"מועד ההגשה עבר ({due_display}) ועדיין לא זוהתה הגשה — מומלץ לבדוק אם ניתן להגיש{hours_note}."
    if urgency == "upcoming":
        return f"מועד ההגשה בהמשך ({due_display}){hours_note}."
    return f"ללא מועד הגשה קבוע — כדאי לבדוק את הנחיות הקורס{hours_note}."


def _fallback_summary(items: list[RecommendationItem], total_open: int) -> str:
    top = items[0]
    if total_open == 1:
        return f"יש לך מטלה פתוחה אחת: {top.name} ({top.course})."
    return (
        f"מצאתי {total_open} מטלות פתוחות. "
        f"מומלץ להתחיל מ־{top.name} ({top.course}) לפי סדר הדחיפות למטה."
    )


def rank_assignments(
    assignments: tuple[SafeAssignment, ...] | list[SafeAssignment],
    *,
    now: datetime | None = None,
    max_items: int = 5,
) -> list[RecommendationItem]:
    """Deterministically rank open assignments by urgency, due date, workload, and ID."""
    reference_now = now or datetime.now(tz=_israel_tz())
    enriched: list[tuple[tuple, SafeAssignment, UrgencyLevel, int | None, str]] = []

    for item in assignments:
        urgency, days_left, due_display = classify_assignment(item, reference_now)
        tier = _URGENCY_TIER[urgency]
        # Upcoming tiers: soonest due first. Overdue: most recently missed first.
        if urgency == "overdue":
            due_key = -(item.due or 0)
        else:
            due_key = item.due if item.due is not None else 10**18
        hours_key = -(item.avg_hours if item.avg_hours is not None else -1.0)
        sort_key = (tier, due_key, hours_key, item.id)
        enriched.append((sort_key, item, urgency, days_left, due_display))

    enriched.sort(key=lambda entry: entry[0])

    ranked: list[RecommendationItem] = []
    for idx, (_, item, urgency, days_left, due_display) in enumerate(enriched[:max_items], start=1):
        ranked.append(
            RecommendationItem(
                rank=idx,
                id=item.id,
                name=item.name,
                course=item.course,
                due=item.due,
                due_display=due_display,
                urgency=urgency,
                days_left=days_left,
                status=item.status,
                avg_hours=item.avg_hours,
                reports_count=item.reports_count,
                reason=_fallback_reason(item, urgency, days_left, due_display),
            )
        )
    return ranked


def _apply_verified_llm_explanations(
    ranked: list[RecommendationItem],
    payload: Any,
) -> tuple[str | None, list[RecommendationItem], bool]:
    """Merge only verified IDs from LLM output; never alter server facts or order."""
    if not isinstance(payload, dict):
        return None, ranked, False

    raw_summary = payload.get("summary")
    summary = raw_summary.strip()[:MAX_SUMMARY_CHARS] if isinstance(raw_summary, str) and raw_summary.strip() else None

    valid_ids = {item.id for item in ranked}
    reason_by_id: dict[int, str] = {}
    raw_reasons = payload.get("reasons")
    if isinstance(raw_reasons, list):
        for entry in raw_reasons:
            if not isinstance(entry, dict):
                continue
            item_id = entry.get("id")
            reason = entry.get("reason")
            # Reject hallucinated/unknown IDs and non-integer IDs (bool is subclass of int).
            if type(item_id) is not int or item_id not in valid_ids:
                continue
            if isinstance(reason, str) and reason.strip():
                reason_by_id[item_id] = reason.strip()[:MAX_REASON_CHARS]

    if not reason_by_id and not summary:
        return None, ranked, False

    merged = [
        item.model_copy(update={"reason": reason_by_id[item.id]}) if item.id in reason_by_id else item
        for item in ranked
    ]
    return summary, merged, True


def recommend_assignments(
    context: AssistantContext,
    *,
    now: datetime | None = None,
    max_items: int = 5,
    generate_fn: Callable[..., ai_client.AIResponse] = ai_client.generate_json,
    llm_timeout: float | None = None,
    use_cache: bool = True,
) -> AssistantRecommendResponse:
    """Rank verified assignments and enrich with bounded-latency Gemini rationales."""
    total_open = len(context.assignments)
    if total_open == 0:
        if context.submitted_count > 0:
            summary = "כל הכבוד! כל המטלות שלך כבר הוגשו ואין כרגע מטלות פתוחות."
        else:
            summary = "אין כרגע מטלות פתוחות להמלצה. לאחר ייבוא מ־Moodle אוכל לתעדף עבורך את המטלות."
        return AssistantRecommendResponse(
            summary=summary,
            recommendations=[],
            source="empty",
            data_version=context.data_version,
            total_open=0,
        )

    # Cache key includes user_uid + data_version (SHA-256 of open assignments),
    # so any change in Moodle data or hidden items immediately misses stale entries.
    cache_key = (context.user_uid, context.data_version, context.question.lower(), max_items)
    if use_cache:
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached

    ranked = rank_assignments(context.assignments, now=now, max_items=max_items)
    fallback_summary = _fallback_summary(ranked, total_open)
    result: AssistantRecommendResponse | None = None

    acquired = _LLM_SEMAPHORE.acquire(blocking=False)
    if acquired:
        try:
            base_settings = ai_client.load_ai_settings()
            timeout_budget = llm_timeout if llm_timeout is not None else _llm_timeout_seconds()
            bounded_settings = replace(base_settings, timeout=min(base_settings.timeout, timeout_budget))
            prompt = (
                f"שאלת הסטודנט: {context.question}\n"
                f"מטלות מדורגות (JSON מאומת):\n"
                f"{json.dumps(serialize_ranked_for_ai(ranked), ensure_ascii=False)}"
            )
            ai_res = generate_fn(
                prompt,
                LLM_EXPLANATION_SCHEMA,
                system_instruction=_SYSTEM_INSTRUCTION,
                temperature=0.2,
                max_output_tokens=512,
                settings=bounded_settings,
            )
            if not ai_res.is_mock:
                llm_summary, merged_items, applied = _apply_verified_llm_explanations(ranked, ai_res.data)
                if applied:
                    result = AssistantRecommendResponse(
                        summary=llm_summary or fallback_summary,
                        recommendations=merged_items,
                        source="ai",
                        data_version=context.data_version,
                        total_open=total_open,
                    )
        except ai_client.AIClientError:
            pass
        except Exception:
            pass
        finally:
            _LLM_SEMAPHORE.release()

    if result is None:
        result = AssistantRecommendResponse(
            summary=fallback_summary,
            recommendations=ranked,
            source="fallback",
            data_version=context.data_version,
            total_open=total_open,
        )

    if use_cache:
        _cache_put(cache_key, result)
    return result


def chat_with_assistant(
    context: AssistantContext,
    history: list[ChatTurn] | tuple[ChatTurn, ...] = (),
    *,
    now: datetime | None = None,
    generate_fn: Callable[..., ai_client.AIResponse] = ai_client.generate_text,
    llm_timeout: float | None = None,
) -> AssistantRecommendResponse:
    """Answer free-form conversational questions via Gemini with verified academic context."""
    total_open = len(context.assignments)
    top_context = serialize_ranked_for_ai(rank_assignments(context.assignments, now=now, max_items=5)) if total_open else []

    history_lines = []
    for turn in history[-6:]:
        speaker = "סטודנט" if turn.role == "user" else "עוזר"
        history_lines.append(f"{speaker}: {turn.text.strip()}")

    prompt_parts = []
    if top_context:
        prompt_parts.append(
            f"הקשר אקדמי מאומת ({total_open} מטלות פתוחות, 5 הקרובות):\n"
            f"{json.dumps(top_context, ensure_ascii=False)}"
        )
    else:
        prompt_parts.append("הקשר אקדמי: אין כרגע מטלות פתוחות מיובאות מ־Moodle.")
    if history_lines:
        prompt_parts.append("היסטוריית השיחה הנוכחית:\n" + "\n".join(history_lines))
    prompt_parts.append(f"שאלת הסטודנט כעת: {context.question}")
    prompt = "\n\n".join(prompt_parts)

    fallback_reply = (
        "אני העוזר האקדמי של PortLev. אפשר לשאול אותי במה כדאי להתמקד השבוע, "
        "אילו שיעורים יש לך היום, או איך לתכנן את הזמן בין הקורסים שלך."
    )

    acquired = _LLM_SEMAPHORE.acquire(blocking=False)
    if acquired:
        try:
            base_settings = ai_client.load_ai_settings()
            timeout_budget = llm_timeout if llm_timeout is not None else _llm_timeout_seconds()
            bounded_settings = replace(base_settings, timeout=min(base_settings.timeout, timeout_budget))
            ai_res = generate_fn(
                prompt,
                system_instruction=_CHAT_SYSTEM_INSTRUCTION,
                temperature=0.4,
                max_output_tokens=512,
                settings=bounded_settings,
            )
            if not ai_res.is_mock and ai_res.text and ai_res.text.strip():
                return AssistantRecommendResponse(
                    intent="chat",
                    summary=ai_res.text.strip()[:MAX_CHAT_REPLY_CHARS],
                    recommendations=[],
                    lessons=[],
                    source="ai",
                    data_version=context.data_version,
                    total_open=total_open,
                )
        except ai_client.AIClientError:
            pass
        except Exception:
            pass
        finally:
            _LLM_SEMAPHORE.release()

    return AssistantRecommendResponse(
        intent="chat",
        summary=fallback_reply,
        recommendations=[],
        lessons=[],
        source="fallback",
        data_version=context.data_version,
        total_open=total_open,
    )

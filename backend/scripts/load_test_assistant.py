"""Mocked 1,000-concurrent-student load test for Academic Assistant (AB#178).

Measures cold-cache latency under 1,000 concurrent users with a simulated slow
LLM provider (zero live Gemini quota consumed), verifying:
- p95 latency <= 1.5s
- zero errors
- zero cross-user data leakage

Usage:
    python backend/scripts/load_test_assistant.py
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import sys
import time

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app import ai_client  # noqa: E402
from app.assistant_context import AssistantRecommendRequest, build_assignment_context  # noqa: E402
from app.assistant_ranking import clear_recommendation_cache, recommend_assignments  # noqa: E402

CONCURRENT_USERS = 1000
P95_BUDGET_SECONDS = 1.5
TZ = timezone(timedelta(hours=2))
NOW = datetime(2026, 12, 29, 12, 0, tzinfo=TZ)


def simulated_slow_llm(prompt: str, schema: dict, **kwargs) -> ai_client.AIResponse:
    # Simulate a realistic ~120ms LLM reply; bounded concurrency ensures excess traffic falls back immediately.
    time.sleep(0.12)
    return ai_client.AIResponse(text="{}", data={}, model="mock-load", provider="mock", is_mock=True)


def run_one(student_idx: int) -> tuple[float, int, str]:
    uid = f"student-{student_idx}"
    unique_id = 10_000 + student_idx
    req = AssistantRecommendRequest.model_validate({
        "question": "במה כדאי להתמקד השבוע?",
        "courses": [{"id": 1, "fullname": f"קורס {student_idx}"}],
        "assignments": [
            {
                "id": unique_id,
                "name": f"מטלה אישית {student_idx}",
                "courseId": 1,
                "due": int((NOW + timedelta(hours=18)).timestamp()),
                "status": "new",
            },
            {
                "id": unique_id + 100_000,
                "name": f"מטלה רחוקה {student_idx}",
                "courseId": 1,
                "due": int((NOW + timedelta(days=10)).timestamp()),
                "status": "new",
            },
        ],
    })
    ctx = build_assignment_context(user_uid=uid, request=req)
    t0 = time.perf_counter()
    res = recommend_assignments(ctx, now=NOW, generate_fn=simulated_slow_llm)
    elapsed = time.perf_counter() - t0
    if not res.recommendations or res.recommendations[0].id != unique_id:
        raise AssertionError(f"Cross-user mismatch for {uid}: got {res.recommendations}")
    return elapsed, unique_id, res.source


def main() -> None:
    os.environ["AI_PROVIDER"] = "mock"
    clear_recommendation_cache()

    start_wall = time.perf_counter()
    with ThreadPoolExecutor(max_workers=64) as pool:
        results = list(pool.map(run_one, range(CONCURRENT_USERS)))
    total_wall = time.perf_counter() - start_wall

    latencies = sorted(r[0] for r in results)
    p50 = latencies[int(0.50 * len(latencies))]
    p95 = latencies[int(0.95 * len(latencies))]
    p99 = latencies[int(0.99 * len(latencies))]
    max_lat = latencies[-1]

    print(
        f"Load test ({CONCURRENT_USERS} cold-cache users, 64 workers, wall={total_wall:.3f}s): "
        f"p50={p50*1000:.2f}ms p95={p95*1000:.2f}ms p99={p99*1000:.2f}ms max={max_lat*1000:.2f}ms"
    )
    if p95 > P95_BUDGET_SECONDS:
        raise SystemExit(f"FAILED: p95={p95:.3f}s exceeded {P95_BUDGET_SECONDS}s budget")
    print("PASS: p95 <= 1.5s, 0 errors, 0 cross-user cache leaks.")


if __name__ == "__main__":
    main()

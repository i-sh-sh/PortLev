"""Does a busy assistant slow down the other screens? (AB#215)

Starts the real app with a slow simulated AI, a fake login and a fake database. Sends 500
assistant questions in one minute, in bursts, and at the same time opens the schedule screen
and /api/health again and again. Exits with an error if any answer is too slow, or if too
few questions really waited for the AI.

    python backend/scripts/load_test_server.py
"""
from concurrent.futures import ThreadPoolExecutor
import json
import multiprocessing
import os
from pathlib import Path
import sys
import time
from unittest.mock import MagicMock
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

PORT = 8015
BURSTS = 10
QUESTIONS_PER_BURST = 50  # more than the 40 threads the server has for all the screens
SECONDS_BETWEEN_BURSTS = 6  # 10 bursts of 50 = 500 questions in one minute
AI_SECONDS = 2.5  # slow, but within the 3 second limit, so the AI is never paused
SCREEN_LIMIT_SECONDS = 1.0  # checked against the slowest answer, because p95 can hide short jams
ASSISTANT_LIMIT_SECONDS = 3.5  # 3 seconds for the AI, and a little more
SCREENS = ("/api/schedule?week_start=2026-12-27", "/api/health")


def run_server() -> None:
    os.environ.update(AI_PROVIDER="gemini", AI_API_KEY="simulated", FIREBASE_PROJECT_ID="load-test")
    os.environ.pop("ASSISTANT_LLM_TIMEOUT_SECONDS", None)
    import uvicorn
    from app import ai_client
    from app.firebase import User, get_current_user
    from app.main import app
    from app.routers import schedule
    from app.schedule_store import ScheduleSnapshot, ScheduleStore

    def slow_ai(request, *, timeout):
        time.sleep(AI_SECONDS)
        return json.dumps({"candidates": [{"content": {"parts": [{"text": "ok"}]}}]}).encode()

    ai_client._send_request = slow_ai
    ScheduleStore.read_snapshot = lambda *args: ScheduleSnapshot("v1", [], [])
    schedule.get_db = MagicMock()
    schedule.run_schedule_cleanup = lambda *args: None
    app.dependency_overrides[get_current_user] = lambda: User("load-test", None, None)
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")


def send(path: str, body: dict | None = None) -> float:
    """Return how long the answer took. Any error stops the test."""
    data = json.dumps(body).encode() if body else None
    request = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", data, {"Content-Type": "application/json"})
    started = time.perf_counter()
    urllib.request.urlopen(request, timeout=30).read()
    return time.perf_counter() - started


def ask_questions() -> list[float]:
    times = []
    with ThreadPoolExecutor(QUESTIONS_PER_BURST) as pool:
        for _ in range(BURSTS):
            next_burst = time.perf_counter() + SECONDS_BETWEEN_BURSTS
            times += pool.map(lambda _: send("/api/assistant/recommend", {"question": "שלום"}),
                              range(QUESTIONS_PER_BURST))
            time.sleep(max(0, next_burst - time.perf_counter()))
    return times


def wait_until_ready() -> None:
    for _ in range(100):
        try:
            send("/api/health")
            return
        except OSError:
            time.sleep(0.2)
    sys.exit("FAILED: the server did not start")


def main() -> None:
    server = multiprocessing.Process(target=run_server, daemon=True)
    server.start()
    wait_until_ready()
    screen_times = []
    with ThreadPoolExecutor(1) as background:
        questions = background.submit(ask_questions)
        while not questions.done():
            screen_times += [send(path) for path in SCREENS]
            time.sleep(0.2)
    answer_times = questions.result()
    server.terminate()

    waited_for_ai = sum(seconds >= AI_SECONDS for seconds in answer_times)
    print(f"{len(answer_times)} questions, {waited_for_ai} answered by the AI, slowest answer {max(answer_times):.2f} s")
    print(f"other screens: slowest answer {max(screen_times):.2f} s")
    if max(screen_times) > SCREEN_LIMIT_SECONDS or max(answer_times) > ASSISTANT_LIMIT_SECONDS:
        sys.exit("FAILED: too slow")
    if waited_for_ai < 10 * BURSTS:  # normally 16 in every burst
        sys.exit("FAILED: the AI was hardly used, so this was not a real load")
    print("PASS")


if __name__ == "__main__":
    main()

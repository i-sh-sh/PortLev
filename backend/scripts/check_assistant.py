"""Check that the assistant answers, and print its board of numbers (AB#215).

Run it inside the server. It sends one real AI request, and exits with an error if the
assistant does not answer or the server is down:
    docker compose exec -T backend python scripts/check_assistant.py
"""
import json
import sys
import urllib.request

URL = "http://127.0.0.1:8000/api/monitoring"


def call(url: str, method: str) -> dict:
    with urllib.request.urlopen(urllib.request.Request(url, method=method), timeout=10) as reply:
        return json.load(reply)


def print_board(numbers: dict) -> None:
    percent, target = numbers["availability_percent"], numbers["target_percent"]
    if percent is None:
        availability = f"no questions yet (target {target}%)"
    else:
        availability = f"{percent}% (target {target}%): {'OK' if percent >= target else 'BELOW TARGET'}"
    rows = {
        "Counting since": numbers["counting_since"],
        "Availability": availability,
        "Questions": numbers["answers"],
        "Not answered": numbers["unavailable"],
        "Backup answers": numbers["backup_answers"],
        "Answer time, p95": f"{numbers['answer_seconds_p95'] or 0} s",
        "AI calls": ", ".join(f"{name} {count}" for name, count in numbers["ai_calls"].items()),
    }
    print("ASSISTANT BOARD")
    for title, value in rows.items():
        print(f"  {title:<18}{value}")


def main(url: str = URL) -> None:
    try:
        available = call(f"{url}/check", "POST")["available"]
        numbers = call(url, "GET")
    except OSError as exc:
        sys.exit(f"FAILED: the server did not answer ({exc})")
    print_board(numbers)
    if not available:
        sys.exit("FAILED: the AI did not answer (expected when AI_PROVIDER=mock)")
    print("OK: the assistant answers")


if __name__ == "__main__":
    main()

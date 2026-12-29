"""Count how well the assistant answers and warn when it falls below the target (AB#215).

Only numbers are stored here, never a question, name, uid or key. They live in memory, so
they start again when the server restarts. See docs/ai-infrastructure.md, section 5.
"""
from collections import Counter, deque
from datetime import datetime, timedelta, timezone
import logging
import threading

log = logging.getLogger("uvicorn.error")

TARGET = 0.999  # the monthly goal: 99.9% of the answers are useful to the student
ALERT_EVERY = timedelta(hours=1)
KEPT_TIMES = 1000  # answer times are measured over the latest answers only


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Monitor:
    def __init__(self):
        self._lock = threading.RLock()
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self._since = self._next_alert = utc_now()
            self._answers = self._unavailable = self._backups = 0
            self._times = deque(maxlen=KEPT_TIMES)
            self._ai_calls = Counter()

    def _start_new_month(self) -> None:
        now = utc_now()
        if (now.year, now.month) != (self._since.year, self._since.month):
            self.reset()

    def record_ai_call(self, outcome: str) -> None:
        """outcome: answered, busy, paused, timeout or error."""
        with self._lock:
            self._start_new_month()
            self._ai_calls[outcome] += 1

    def record_answer(self, available: bool, backup: bool, seconds: float) -> None:
        with self._lock:
            self._start_new_month()
            self._answers += 1
            self._unavailable += not available
            self._backups += backup
            self._times.append(seconds)
            share = 1 - self._unavailable / self._answers
            # At most one warning an hour, so a long outage does not flood the log.
            if not available and share < TARGET and utc_now() >= self._next_alert:
                self._next_alert = utc_now() + ALERT_EVERY
                log.warning("ALERT: assistant availability is %.3f%%, below the 99.9%% target (%d of %d answers failed)",
                            share * 100, self._unavailable, self._answers)

    def summary(self) -> dict:
        with self._lock:
            self._start_new_month()
            total, times = self._answers, sorted(self._times)
            return {
                "counting_since": self._since.isoformat(timespec="seconds"),
                "target_percent": TARGET * 100,
                "answers": total,
                "unavailable": self._unavailable,
                "availability_percent": round(100 * (1 - self._unavailable / total), 3) if total else None,
                "backup_answers": self._backups,
                "answer_seconds_p95": round(times[int(len(times) * 0.95)], 3) if times else None,
                "ai_calls": dict(self._ai_calls),
            }


monitor = Monitor()

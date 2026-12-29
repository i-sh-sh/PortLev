"""Tests for the study-time recommendation (AB#191)."""
from datetime import datetime
from timeit import repeat

import pytest

from app.assistant_context import AssistantRecommendRequest, build_assignment_context
from app.assistant_schedule import ScheduleQueryError, israel_tz
from app.assistant_study import detect_study_query, recommend_study_time
from app.schedule_models import LessonDefinition, OccurrenceException
from app.schedule_store import ScheduleSnapshot, StoredLesson
from app.schedule_service import ScheduleResult, expand_schedule_snapshot

WEEK_QUESTION = "מתי כדאי לי ללמוד השבוע?"


def at(day: str, clock: str) -> datetime:
    return datetime.fromisoformat(f"{day}T{clock}").replace(tzinfo=israel_tz())


SUNDAY_MORNING = at("2026-12-27", "07:00")


def lesson(day: str, start: str, end: str, lesson_id: str = "") -> StoredLesson:
    definition = LessonDefinition("מבני נתונים", start, end, "once", day, day)
    return StoredLesson(lesson_id or f"{day}-{start}", definition)


def full_week(**free_after: str) -> list[StoredLesson]:
    """Lessons until 22:30 every day, except the given days: d29="16:00" is free from 16:15."""
    days = ["2026-12-27", "2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31", "2027-01-01"]
    return [lesson(day, "08:00", free_after.get(f"d{day[-2:]}", "22:30")) for day in days]


def assignment(number: int, due: datetime | None, status: str = "new") -> dict:
    return {
        "id": number, "name": f"תרגיל {number}", "course": "אוטומטים",
        "due": int(due.timestamp()) if due else None, "status": status,
    }


def ask(lessons=(), assignments=(), question=WEEK_QUESTION, now=SUNDAY_MORNING, exceptions=()):
    request = AssistantRecommendRequest(question=question, assignments=list(assignments))
    return recommend_study_time(
        detect_study_query(question, now=now),
        build_assignment_context(user_uid="alice", request=request),
        read_schedule=lambda start, end: expand_schedule_snapshot(
            ScheduleSnapshot("v1", list(lessons), list(exceptions)), start, end),
        now=now,
    )


def slot(answer):
    return (answer.study.date, answer.study.start_time, answer.study.end_time)


def test_longest_window_is_matched_with_the_most_urgent_assignment():
    answer = ask(
        full_week(d28="20:00", d29="16:00"),
        [assignment(1, at("2027-01-20", "23:59")), assignment(2, at("2026-12-30", "23:59"))],
    )
    assert slot(answer) == ("2026-12-29", "16:15", "22:30")
    assert answer.study.weekday_label == "יום שלישי"
    assert answer.study.duration_display == "6 שעות ו־15 דקות"
    assert [item.id for item in answer.recommendations] == [2]
    assert "תרגיל 2" in answer.summary and "יום שלישי" in answer.summary


def test_dense_week_with_many_assignments_is_correct_and_fast():
    """AB#192: the whole answer, from stored lessons to the window and the assignment."""
    lessons = [lesson(f"2026-12-{day}", f"{hour:02d}:{half:02d}", f"{hour:02d}:{half + 10}")
               for day in range(27, 32) for hour in range(8, 23) for half in (0, 30)
               if day != 29 or hour < 16]
    lessons.append(lesson("2027-01-01", "08:00", "13:00"))
    assignments = [assignment(number, at("2027-01-20", "23:59")) for number in range(1, 200)]
    assignments.append(assignment(200, at("2026-12-30", "23:59")))

    answer = ask(lessons, assignments)
    assert slot(answer) == ("2026-12-29", "15:55", "22:30")
    assert [item.id for item in answer.recommendations] == [200]

    seconds = min(repeat(lambda: ask(lessons, assignments), number=1, repeat=5))
    print(f"full recommendation: {seconds * 1000:.2f} ms")
    assert seconds < 0.2


def test_equal_windows_choose_the_earlier_one():
    assert slot(ask(full_week(d28="18:00", d30="18:00"))) == ("2026-12-28", "18:15", "22:30")


def test_window_must_start_before_the_deadline_and_ends_by_it():
    lessons = full_week(d29="16:00", d31="12:00")  # Thursday is longer, but too late
    answer = ask(lessons, [assignment(1, at("2026-12-29", "20:00"))])
    assert slot(answer) == ("2026-12-29", "16:15", "20:00")


def test_no_free_time_before_the_deadline_is_said_and_a_later_window_is_shown():
    answer = ask(full_week(d31="12:00"), [assignment(1, at("2026-12-29", "20:00"))])
    assert slot(answer)[0] == "2026-12-31"
    assert "לא נשאר זמן פנוי לפני ההגשה של תרגיל 1" in answer.summary


def test_an_overdue_assignment_does_not_limit_the_window():
    answer = ask(full_week(d31="12:00"), [assignment(1, at("2026-12-20", "20:00"))])
    assert slot(answer)[0] == "2026-12-31"
    assert answer.recommendations[0].urgency == "overdue"
    assert "לא נשאר זמן פנוי" not in answer.summary


def test_without_assignments_the_window_is_still_shown():
    answer = ask(full_week(d29="16:00"), [assignment(1, at("2026-12-30", "20:00"), "submitted")])
    assert slot(answer)[0] == "2026-12-29"
    assert answer.recommendations == []
    assert "אין כרגע מטלות פתוחות" in answer.summary


def test_without_free_time_nothing_is_invented():
    answer = ask(full_week(), [assignment(1, at("2026-12-30", "20:00"))])
    assert answer.study is None
    assert "לא נשאר לך זמן פנוי" in answer.summary
    assert [item.id for item in answer.recommendations] == [1]
    assert ask(full_week()).source == "empty"


def test_free_time_shorter_than_half_an_hour_is_ignored():
    assert ask(full_week(d29="21:50")).study is None  # free 22:05-22:30
    assert ask(full_week(d29="21:45")).study.minutes == 30


def test_time_that_has_passed_is_not_recommended():
    answer = ask(full_week(d28="10:00", d29="16:00"), now=at("2026-12-29", "17:02"))
    assert slot(answer) == ("2026-12-29", "17:05", "22:30")


@pytest.mark.parametrize("now", [at("2027-01-01", "13:30"), at("2027-01-02", "12:00")])
def test_after_friday_noon_the_week_is_over(now):
    assert ask(now=now).study is None


@pytest.mark.parametrize(("ends", "sessions"), [
    ("19:15", [("19:30", "22:30")]),  # exactly three hours
    ("19:00", [("19:15", "22:15")]),  # five minutes left after the break: no second session
    ("16:00", [("16:15", "19:15"), ("19:25", "22:25")]),
    ("08:30", [("08:45", "11:45"), ("11:55", "14:55")]),  # never more than two
])
def test_long_windows_are_split_into_sessions(ends, sessions):
    answer = ask(full_week(d29=ends))
    assert [(s.start_time, s.end_time) for s in answer.study.sessions] == sessions


def test_a_cancelled_lesson_frees_its_time():
    lessons = full_week()
    cancelled = OccurrenceException(lesson_id=lessons[2].id, date="2026-12-29", is_cancelled=True)
    assert slot(ask(lessons, exceptions=[cancelled])) == ("2026-12-29", "08:00", "22:30")


def test_empty_schedule_flag_uses_actual_occurrences_including_cancellations():
    weekly = StoredLesson('weekly', LessonDefinition(
        'Weekly', '09:00', '10:00', 'weekly', '2026-12-27', '2027-03-01'))
    assert ask([weekly], question='מתי כדאי לי ללמוד היום?').schedule_is_empty is False
    assert ask([weekly], question='מתי כדאי לי ללמוד היום?', exceptions=[
        OccurrenceException('weekly', '2026-12-27', is_cancelled=True),
    ]).schedule_is_empty is True


def test_an_empty_schedule_is_reported():
    assert ask().schedule_is_empty is True
    assert ask(full_week()).schedule_is_empty is False


def test_next_week_skips_assignments_due_before_it():
    answer = ask(
        question="מתי יש לי זמן פנוי בשבוע הבא?",
        assignments=[assignment(1, at("2026-12-29", "20:00")), assignment(2, at("2027-01-07", "20:00"))],
    )
    assert answer.study.date == "2027-01-03"
    assert answer.recommendations[0].id == 2


@pytest.mark.parametrize(("question", "start", "end"), [
    (WEEK_QUESTION, "2026-12-29", "2027-01-02"),
    ("יש לי חלון פנוי בין השיעורים היום?", "2026-12-29", "2026-12-29"),
    ("מתי אני פנוי מחר?", "2026-12-30", "2026-12-30"),
    ("מתי אני פנויה מחרתיים?", "2026-12-31", "2026-12-31"),
    ("מתי כדאי ללמוד ביום ראשון?", "2027-01-03", "2027-01-03"),
    ("מתי כדאי ללמוד בשבוע הבא?", "2027-01-03", "2027-01-09"),
])
def test_the_question_sets_the_dates(question, start, end):
    query = detect_study_query(question, now=at("2026-12-29", "10:00"))
    assert (query.start_date.isoformat(), query.end_date.isoformat()) == (start, end)


@pytest.mark.parametrize("question", [
    "במה כדאי להתמקד השבוע?", "אילו שיעורים יש לי היום?", "איזה חדר פנוי עכשיו?", "מתי השיעור הבא שלי?",
])
def test_other_questions_are_left_to_the_other_engines(question):
    assert detect_study_query(question) is None


def test_storage_failure_is_an_error_and_not_a_free_week():
    def broken(start, end):
        raise RuntimeError("Firestore unavailable")

    request = AssistantRecommendRequest(question=WEEK_QUESTION)
    with pytest.raises(ScheduleQueryError):
        recommend_study_time(
            detect_study_query(WEEK_QUESTION),
            build_assignment_context(user_uid="alice", request=request),
            read_schedule=broken,
        )


def test_the_route_reads_only_the_signed_in_students_schedule(monkeypatch):
    from fastapi.testclient import TestClient

    from app import firebase
    from app.main import app
    from app.routers import assistant

    asked_for = []

    def read_schedule(uid, start, end):
        asked_for.append(uid)
        return ScheduleResult(start, end, 'v1', [])

    monkeypatch.setattr(firebase, "verify_id_token", lambda token: firebase.User(uid=token, email=None, name=None))
    monkeypatch.setattr(assistant, "get_user_schedule", read_schedule)
    client = TestClient(app)
    body = {"question": "מתי כדאי לי ללמוד בשבוע הבא?", "uid": "bob"}

    assert client.post("/api/assistant/recommend", json=body).status_code == 401
    answer = client.post("/api/assistant/recommend", json=body, headers={"Authorization": "Bearer alice"})
    assert answer.status_code == 200
    assert answer.json()["intent"] == "study"
    assert answer.json()["study"]["start_time"] == "08:00"
    assert asked_for == ["alice"]

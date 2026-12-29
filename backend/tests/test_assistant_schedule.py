"""Tests for Academic Assistant schedule & daily-agenda Q&A (AB#198, AB#199, AB#200)."""
from __future__ import annotations

from datetime import date, datetime, timezone
import unittest

from app.assistant_schedule import (
    UNKNOWN_ROOM_LABEL,
    ScheduleQueryError,
    answer_schedule_question,
    detect_schedule_query,
    israel_today,
)
from app.schedule_models import LessonDefinition, OccurrenceException
from app.schedule_store import ScheduleSnapshot, StoredLesson
from app.schedule_service import expand_schedule_snapshot


def sample_snapshot() -> ScheduleSnapshot:
    """Synthetic schedule covering multiple days, overrides, cancellations and missing room."""
    return ScheduleSnapshot(
        schedule_version="v7",
        lessons=[
            StoredLesson(
                id="l1",
                lesson=LessonDefinition(
                    course_name="151111.2.5787 - מערכות הפעלה",
                    start_time="12:00",
                    end_time="14:00",
                    recurrence="weekly",
                    first_date="2026-12-22",  # Tuesday
                    until_date="2027-03-01",
                    room="בניין לב, חדר 305",
                    lesson_type="lecture",
                ),
            ),
            StoredLesson(
                id="l2",
                lesson=LessonDefinition(
                    course_name="150101.2.5787 - אוטומטים ושפות פורמליות",
                    start_time="09:00",
                    end_time="11:00",
                    recurrence="weekly",
                    first_date="2026-12-22",  # Tuesday (earlier than l1 -> must sort first)
                    until_date="2027-03-01",
                    room=None,
                    lesson_type="practice",
                ),
            ),
            StoredLesson(
                id="l3",
                lesson=LessonDefinition(
                    course_name="150090.2.5787 - מבני נתונים ב",
                    start_time="14:00",
                    end_time="16:00",
                    recurrence="weekly",
                    first_date="2026-12-23",  # Wednesday
                    until_date="2027-03-01",
                    room="חדר 102",
                    lesson_type="lecture",
                ),
            ),
            StoredLesson(
                id="l4",
                lesson=LessonDefinition(
                    course_name="קורס מבוטל",
                    start_time="16:00",
                    end_time="18:00",
                    recurrence="weekly",
                    first_date="2026-12-22",  # Tuesday, cancelled on 2026-12-29
                    until_date="2027-03-01",
                    room="חדר 201",
                ),
            ),
        ],
        exceptions=[
            OccurrenceException(
                lesson_id="l4",
                date="2026-12-29",
                is_cancelled=True,
            ),
            OccurrenceException(
                lesson_id="l1",
                date="2026-12-29",
                changes={"room": "בניין שרייבר 410"},
            ),
        ],
    )


class AssistantScheduleIntentTests(unittest.TestCase):
    """AB#198: intent detection and Israel timezone rollover."""

    def test_israel_midnight_rollover_from_utc(self):
        # 2026-12-28 22:30 UTC is already 2026-12-29 00:30 in Asia/Jerusalem (UTC+2 in winter).
        utc_late = datetime(2026, 12, 28, 22, 30, tzinfo=timezone.utc)
        self.assertEqual(israel_today(utc_late), date(2026, 12, 29))

        q = detect_schedule_query("אילו שיעורים יש לי היום?", now=utc_late)
        self.assertIsNotNone(q)
        self.assertEqual(q.start_date, date(2026, 12, 29))
        self.assertEqual(q.end_date, date(2026, 12, 29))
        self.assertTrue(q.is_single_day)

    def test_assignment_priority_questions_stay_on_assignment_path(self):
        now = datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)
        for q in [
            "במה כדאי להתמקד השבוע?",
            "אילו מטלות דחופות יש לי להגשה?",
            "מה הדדליין הכי קרוב?",
        ]:
            with self.subTest(question=q):
                self.assertIsNone(detect_schedule_query(q, now=now))

    def test_tomorrow_and_weekday_and_location_intents(self):
        tue = datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)  # Tuesday

        q_tmrw = detect_schedule_query("מה המערכת שלי מחר?", now=tue)
        self.assertIsNotNone(q_tmrw)
        self.assertEqual(q_tmrw.start_date, date(2026, 12, 30))

        q_wed = detect_schedule_query("אילו שיעורים יש לי ביום רביעי?", now=tue)
        self.assertIsNotNone(q_wed)
        self.assertEqual(q_wed.start_date, date(2026, 12, 30))

        q_loc = detect_schedule_query("באיזה חדר השיעור של מבני נתונים?", now=tue)
        self.assertIsNotNone(q_loc)
        self.assertTrue(q_loc.is_location_question)
        self.assertIn("מבני", q_loc.course_terms)


class AssistantScheduleAnswerTests(unittest.TestCase):
    """AB#199, AB#200: chronological ordering, missing rooms, empty day, and error safety."""

    def test_today_lessons_sorted_with_exception_override_and_unknown_room(self):
        tue = datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)
        q = detect_schedule_query("אילו שיעורים יש לי היום?", now=tue)
        snap = sample_snapshot()

        res = answer_schedule_question(q, read_schedule=lambda start, end: expand_schedule_snapshot(snap, start, end))
        self.assertEqual(res.intent, "schedule")
        self.assertEqual(res.recommendations, [])
        self.assertEqual(res.schedule_version, "v7")
        # l4 was cancelled on 2026-12-29; l2 (09:00) comes before l1 (12:00).
        self.assertEqual([item.id for item in res.lessons], ["l2", "l1"])
        self.assertEqual(res.lessons[0].course_name, "אוטומטים ושפות פורמליות")
        self.assertIsNone(res.lessons[0].room)
        self.assertEqual(res.lessons[0].room_display, UNKNOWN_ROOM_LABEL)
        # l1's room override on 2026-12-29 is reflected.
        self.assertEqual(res.lessons[1].room, "בניין שרייבר 410")
        self.assertEqual(res.lessons[1].room_display, "בניין שרייבר 410")

    def test_course_location_question_filters_only_matching_course(self):
        tue = datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)
        q = detect_schedule_query("באיזה חדר השיעור של מבני נתונים?", now=tue)
        snap = sample_snapshot()

        res = answer_schedule_question(q, read_schedule=lambda start, end: expand_schedule_snapshot(snap, start, end))
        self.assertEqual(res.intent, "schedule")
        self.assertEqual([item.id for item in res.lessons], ["l3"])
        self.assertEqual(res.lessons[0].room_display, "חדר 102")
        self.assertEqual(res.lessons[0].start_time, "14:00")

    def test_day_with_no_lessons_returns_clean_empty_schedule_without_assignments(self):
        tue = datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)
        q = detect_schedule_query("אילו שיעורים יש לי ביום חמישי?", now=tue)  # Thursday 2026-12-31
        snap = sample_snapshot()

        res = answer_schedule_question(q, read_schedule=lambda start, end: expand_schedule_snapshot(snap, start, end))
        self.assertEqual(res.intent, "schedule")
        self.assertEqual(res.source, "empty")
        self.assertEqual(res.lessons, [])
        self.assertEqual(res.recommendations, [])
        self.assertIn("אין לך שיעורים", res.summary)

    def test_storage_failure_raises_explicit_error_instead_of_empty_schedule(self):
        tue = datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)
        q = detect_schedule_query("אילו שיעורים יש לי היום?", now=tue)

        def broken_store(_s, _e):
            raise RuntimeError("Firestore unavailable")

        with self.assertRaises(ScheduleQueryError):
            answer_schedule_question(q, read_schedule=broken_store)

    def test_expand_snapshot_handles_once_and_weekly_across_range(self):
        snap = ScheduleSnapshot(
            schedule_version="v1",
            lessons=[
                StoredLesson(
                    id="once1",
                    lesson=LessonDefinition(
                        course_name="סדנה חד פעמית",
                        start_time="10:00",
                        end_time="11:30",
                        recurrence="once",
                        first_date="2026-12-31",
                        until_date="2026-12-31",
                        room=None,
                    ),
                )
            ],
            exceptions=[],
        )
        q = detect_schedule_query('מה המערכת שלי השבוע?', now=datetime(2026, 12, 29))
        response = answer_schedule_question(q, read_schedule=lambda start, end: expand_schedule_snapshot(snap, start, end))
        self.assertEqual(len(response.lessons), 1)
        self.assertEqual(response.lessons[0].date, "2026-12-31")
        self.assertEqual(response.lessons[0].room_display, UNKNOWN_ROOM_LABEL)


if __name__ == "__main__":
    unittest.main()

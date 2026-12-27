"""Unit tests for the lesson data model, with no database connection."""

import unittest

from app.schedule_models import LessonDefinition, OccurrenceException


def make_lesson(**overrides):
    fields = {
        "course_name": "Operating Systems",
        "start_time": "10:00",
        "end_time": "12:00",
        "recurrence": "weekly",
        "first_date": "2026-12-27",
        "until_date": "2027-03-01",
    }
    fields.update(overrides)
    return LessonDefinition(**fields)


class TestLessonDefinition(unittest.TestCase):
    def test_weekly_lesson_is_one_record(self):
        lesson = make_lesson()
        self.assertEqual(lesson.to_dict(), {
            "course_name": "Operating Systems",
            "start_time": "10:00",
            "end_time": "12:00",
            "recurrence": "weekly",
            "first_date": "2026-12-27",
            "until_date": "2027-03-01",
            "room": None,
            "color": None,
        })

    def test_single_lesson(self):
        lesson = make_lesson(recurrence="once", until_date="2026-12-27")
        self.assertEqual(lesson.first_date, lesson.until_date)

    def test_name_validation(self):
        for name in ("", "   ", "A" * 101, None):
            with self.subTest(name=name), self.assertRaises(ValueError):
                make_lesson(course_name=name)

    def test_time_validation(self):
        for start, end in (("8:00", "10:00"), ("10:00", "24:00"), ("10:60", "12:00"),
                           ("12:00", "12:00"), ("23:00", "01:00")):
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                make_lesson(start_time=start, end_time=end)

    def test_date_validation(self):
        for value in ("2026-02-30", "20261227", "2026-2-7", None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                make_lesson(first_date=value)

    def test_recurrence_validation(self):
        for recurrence, until in (("daily", "2027-03-01"), ("once", "2027-03-01"),
                                  ("weekly", "2026-12-26")):
            with self.subTest(recurrence=recurrence, until=until), self.assertRaises(ValueError):
                make_lesson(recurrence=recurrence, until_date=until)

    def test_optional_fields_and_normalization(self):
        lesson = make_lesson(course_name="  Algorithms  ", room=" 305 ", color="#aabbcc")
        self.assertEqual((lesson.course_name, lesson.room, lesson.color), ("Algorithms", "305", "#AABBCC"))
        self.assertIsNone(make_lesson(room="   ").room)
        with self.assertRaises(ValueError):
            make_lesson(room=305)
        with self.assertRaises(ValueError):
            make_lesson(color="#abc")


class TestOccurrenceException(unittest.TestCase):
    def test_partial_override_keeps_other_fields_and_allows_null_room(self):
        lesson = make_lesson(room="305")
        exception = OccurrenceException("id", "2027-01-03", {"room": None})
        updated = exception.apply_to(lesson)
        self.assertIsNone(updated.room)
        self.assertEqual(updated.start_time, lesson.start_time)
        self.assertEqual(lesson.room, "305")

    def test_invalid_exception_fields(self):
        for changes in ({}, {"date": "2027-01-10"}, {"recurrence": "once"}, {"color": "#FFFFFF"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                OccurrenceException("id", "2027-01-03", changes)
        with self.assertRaises(ValueError):
            OccurrenceException("id", "2027-02-30", is_cancelled=True)

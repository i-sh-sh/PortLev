"""Study window calculation (AB#190, AB#192), with sample lessons in the docs/schedule-api.md shape."""
import random
from datetime import date, timedelta
from timeit import repeat

import pytest

from app.study_windows import study_windows


SUNDAY = date(2026, 12, 27)
MONDAY = date(2026, 12, 28)
FRIDAY = date(2027, 1, 1)
SATURDAY = date(2027, 1, 2)


def lesson(start, end, day=MONDAY):
    return {"id": f"{day}-{start}", "course_name": "מערכות הפעלה", "date": day.isoformat(),
            "start_time": start, "end_time": end, "room": None, "color": None}


def windows(*lessons, day=MONDAY):
    return [(w.start_time, w.end_time, w.minutes) for w in study_windows(list(lessons), day, day)]


def test_empty_day_is_one_window():
    assert windows() == [("08:00", "22:30", 870)]


def test_adjacent_lessons_and_a_break():
    assert windows(lesson("09:00", "10:30"), lesson("10:30", "12:00"), lesson("14:00", "16:00")) == [
        ("08:00", "09:00", 60), ("12:15", "14:00", 105), ("16:15", "22:30", 375)]


def test_overlapping_and_nested_lessons_in_any_order():
    assert windows(lesson("11:00", "11:30"), lesson("12:00", "14:00"), lesson("10:00", "13:00")) == [
        ("08:00", "10:00", 120), ("14:15", "22:30", 495)]


@pytest.mark.parametrize("next_start, expected", [
    ("11:15", []),
    ("11:16", [("11:15", "11:16", 1)]),
])
def test_break_as_long_as_the_preparation_is_not_a_window(next_start, expected):
    found = windows(lesson("08:00", "11:00"), lesson(next_start, "22:30"))
    assert found == expected


@pytest.mark.parametrize("start, end, expected", [
    ("08:00", "10:00", [("10:15", "22:30", 735)]),
    ("20:00", "21:30", [("08:00", "20:00", 720), ("21:45", "22:30", 45)]),
    ("20:30", "22:30", [("08:00", "20:30", 750)]),
    ("20:30", "22:20", [("08:00", "20:30", 750)]),  # preparation ends after 22:30
    ("07:00", "09:00", [("09:15", "22:30", 795)]),
    ("07:00", "07:50", [("08:05", "22:30", 865)]),  # preparation crosses 08:00
    ("21:30", "23:30", [("08:00", "21:30", 810)]),
    ("07:00", "23:30", []),
])
def test_borders_of_the_day(start, end, expected):
    assert windows(lesson(start, end)) == expected


@pytest.mark.parametrize("start, end", [("06:00", "07:00"), ("22:30", "23:30"), ("22:45", "23:45")])
def test_lesson_outside_the_range_changes_nothing(start, end):
    assert windows(lesson(start, end)) == [("08:00", "22:30", 870)]


def test_friday_ends_at_13_and_saturday_is_skipped():
    assert windows(day=FRIDAY) == [("08:00", "13:00", 300)]
    assert windows(lesson("12:00", "14:00", FRIDAY), day=FRIDAY) == [("08:00", "12:00", 240)]
    assert windows(day=SATURDAY) == []


def test_week_is_ordered_and_a_lesson_affects_only_its_own_date():
    found = study_windows([lesson("08:00", "19:00")], SUNDAY, SATURDAY)
    assert [(w.date, w.minutes) for w in found] == [
        ("2026-12-27", 870), ("2026-12-28", 195), ("2026-12-29", 870),
        ("2026-12-30", 870), ("2026-12-31", 870), ("2027-01-01", 300)]


@pytest.mark.parametrize("start, end", [("12:00", "10:00"), ("10:00", "10:00")])
def test_lesson_that_does_not_end_after_it_starts_is_rejected(start, end):
    with pytest.raises(ValueError):
        windows(lesson(start, end))


def test_random_days_match_a_minute_by_minute_check():
    rng = random.Random(190)
    for _ in range(300):
        slots = []
        for _ in range(rng.randint(0, 7)):
            start = rng.randint(6 * 60, 22 * 60)
            slots.append((start, start + rng.randint(1, 100)))
        found = windows(*(lesson(*(f"{m // 60:02d}:{m % 60:02d}" for m in slot)) for slot in slots))

        free = {m for m in range(8 * 60, 22 * 60 + 30) if not any(s <= m < e + 15 for s, e in slots)}
        covered = []
        for start, end, minutes in found:
            first, last = (int(t[:2]) * 60 + int(t[3:]) for t in (start, end))
            assert minutes == last - first > 0
            covered += range(first, last)
        assert len(covered) == len(set(covered))
        assert set(covered) == free


def test_dense_week_is_correct_and_fast():
    """AB#192: ten overlapping 10-minute lessons every half hour, all week (2,380 lessons)."""
    lessons = [lesson(f"{hour:02d}:{half:02d}", f"{hour:02d}:{half + 10}", SUNDAY + timedelta(days=day))
               for day in range(7) for hour in range(6, 23) for half in (0, 30) for _ in range(10)]

    found = study_windows(lessons, SUNDAY, SATURDAY)
    # 10 minutes of lesson + 15 of preparation leave 5 free minutes in every half hour.
    assert len(found) == 5 * 29 + 10  # Sunday-Thursday until 22:30, Friday until 13:00
    assert {w.minutes for w in found} == {5}
    assert (found[0].start_time, found[0].end_time) == ("08:25", "08:30")

    seconds = min(repeat(lambda: study_windows(lessons, SUNDAY, SATURDAY), number=1, repeat=5))
    print(f"dense week: {seconds * 1000:.2f} ms")
    assert seconds < 0.2

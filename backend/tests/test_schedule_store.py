"""Storage tests using an in-memory substitute: no Firebase credentials needed."""

import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.schedule_models import LessonDefinition, OccurrenceException
from app.schedule_store import ScheduleStore


def make_lesson():
    return LessonDefinition("Algorithms", "10:00", "12:00", "weekly", "2026-12-27", "2027-03-01")


class FakeFirestore:
    """Small fake implementing only the Firestore operations used by this store."""

    def __init__(self):
        self.records = {}
        self.counter = 0
        self.transactions = []

    def collection(self, name):
        return FakeCollection(self, (name,))

    def transaction(self, *, read_only=False):
        """Pin the records for a fake transaction, including the version."""
        transaction = SimpleNamespace(records=deepcopy(self.records), read_only=read_only)
        self.transactions.append(transaction)
        return transaction

    def batch(self):
        batch = Mock()
        writes = []
        batch.create.side_effect = lambda ref, data: writes.append((ref.path, data, False))
        batch.set.side_effect = lambda ref, data, merge=False: writes.append((ref.path, data, merge))
        batch.delete.side_effect = lambda ref: writes.append((ref.path, None, False))

        def commit():
            for path, data, merge in writes:
                if data is None:
                    self.records.pop(path, None)
                    continue
                previous = self.records.get(path, {}) if merge else {}
                self.records[path] = {**previous, **data}

        batch.commit.side_effect = commit
        return batch


class FakeCollection:
    def __init__(self, db, path, filters=()):
        self.db, self.path = db, path
        self.filters = filters

    def document(self, document_id=None):
        if document_id is None:
            self.db.counter += 1
            document_id = f"lesson-{self.db.counter}"
        return FakeDocument(self.db, (*self.path, document_id))

    def where(self, field, operator, value):
        return FakeCollection(self.db, self.path, (*self.filters, (field, operator, value)))

    def stream(self, *, transaction=None):
        def matches(data):
            for field, operator, value in self.filters:
                if operator == "==" and data.get(field) != value:
                    return False
                if operator == ">=" and data[field] < value:
                    return False
                if operator == "<=" and data[field] > value:
                    return False
            return True

        records = transaction.records if transaction is not None else self.db.records
        return [FakeDocument(self.db, path).get(transaction=transaction) for path, data in records.items()
                if path[:-1] == self.path and matches(data)]


class FakeDocument:
    def __init__(self, db, path):
        self.db, self.path = db, path
        self.id = path[-1]

    def collection(self, name):
        return FakeCollection(self.db, (*self.path, name))

    def get(self, *, transaction=None):
        records = transaction.records if transaction is not None else self.db.records
        data = records.get(self.path)
        return SimpleNamespace(id=self.id, exists=data is not None, to_dict=lambda: dict(data) if data is not None else None)


class TestScheduleStore(unittest.TestCase):
    def setUp(self):
        self.db = FakeFirestore()
        self.alice = ScheduleStore(self.db, "alice")
        self.bob = ScheduleStore(self.db, "bob")

    def test_create_stores_one_series_with_generated_id(self):
        lesson_id = self.alice.create_lesson(make_lesson())
        path = ("users", "alice", "scheduleLessons", lesson_id)
        self.assertEqual(self.db.records[path], {**make_lesson().to_dict(), "is_deleted": False})
        self.assertEqual(len(self.alice.list_lessons()), 1)
        self.assertEqual(self.alice.get_lesson(lesson_id).lesson, make_lesson())

    def test_users_are_isolated(self):
        lesson_id = self.alice.create_lesson(make_lesson())
        self.assertIsNone(self.bob.get_lesson(lesson_id))
        self.assertEqual(self.bob.list_lessons(), [])
        self.assertEqual(self.bob.get_version(), "0")

    def test_version_changes_after_each_write(self):
        self.assertEqual(self.alice.get_version(), "0")
        self.alice.create_lesson(make_lesson())
        first = self.alice.get_version()
        self.alice.create_lesson(make_lesson())
        self.assertNotEqual(first, "0")
        self.assertNotEqual(self.alice.get_version(), first)

    def test_deleted_lessons_are_not_returned(self):
        lesson_id = self.alice.create_lesson(make_lesson())
        self.db.records[("users", "alice", "scheduleLessons", lesson_id)]["is_deleted"] = True
        self.assertIsNone(self.alice.get_lesson(lesson_id))
        self.assertEqual(self.alice.list_lessons(), [])

    def test_missing_or_invalid_ids(self):
        self.assertIsNone(self.alice.get_lesson("missing"))
        with self.assertRaises(ValueError):
            self.alice.get_lesson("../bob/lesson-1")
        with self.assertRaises(ValueError):
            ScheduleStore(self.db, "alice/other")

    def test_storage_revalidates_mutated_model(self):
        lesson = make_lesson()
        lesson.end_time = "09:00"
        with self.assertRaises(ValueError):
            self.alice.create_lesson(lesson)
        self.assertEqual(self.db.records, {})

    def test_save_exception_changes_only_one_occurrence(self):
        lesson_id = self.alice.create_lesson(make_lesson())
        first_version = self.alice.get_version()
        override = OccurrenceException(lesson_id, "2027-01-03", {"room": " 402 "})
        self.alice.save_exception(override)
        saved = self.alice.get_exception(lesson_id, "2027-01-03")
        self.assertEqual(saved.changes, {"room": "402"})
        self.assertEqual(saved.apply_to(make_lesson()).room, "402")
        self.assertEqual(self.alice.get_lesson(lesson_id).lesson, make_lesson())
        self.assertIsNone(self.alice.get_exception(lesson_id, "2027-01-10"))
        self.assertNotEqual(self.alice.get_version(), first_version)
        self.assertEqual(self.db.records[("users", "alice", "scheduleExceptions", f"{lesson_id}:2027-01-03")], saved.to_dict())

    def test_cancel_and_replace_same_exception(self):
        lesson_id = self.alice.create_lesson(make_lesson())
        self.alice.save_exception(OccurrenceException(lesson_id, "2027-01-03", {"room": "402"}))
        self.alice.save_exception(OccurrenceException(lesson_id, "2027-01-03", {"room": "402"}, True))
        saved = self.alice.get_exception(lesson_id, "2027-01-03")
        self.assertTrue(saved.is_cancelled)
        self.assertEqual(saved.changes, {"room": "402"})
        self.assertEqual(len(self.alice.list_exceptions("2027-01-01", "2027-01-31")), 1)

    def test_exception_query_range_and_user_isolation(self):
        lesson_id = self.alice.create_lesson(make_lesson())
        for day in ("2026-12-27", "2027-01-03", "2027-01-10", "2027-01-17"):
            self.alice.save_exception(OccurrenceException(lesson_id, day, is_cancelled=True))
        result = self.alice.list_exceptions("2027-01-03", "2027-01-10")
        self.assertEqual({item.date for item in result}, {"2027-01-03", "2027-01-10"})
        self.assertEqual(self.bob.list_exceptions("2027-01-03", "2027-01-10"), [])
        self.assertIsNone(self.bob.get_exception(lesson_id, "2027-01-03"))
        with self.assertRaises(ValueError):
            self.bob.save_exception(OccurrenceException(lesson_id, "2027-01-03", is_cancelled=True))
        with self.assertRaises(ValueError):
            self.alice.list_exceptions("2027-01-10", "2027-01-03")

    def test_invalid_occurrences_do_not_write(self):
        lesson_id = self.alice.create_lesson(make_lesson())
        version = self.alice.get_version()
        for day in ("2026-12-20", "2027-01-04", "2027-03-07"):
            with self.subTest(day=day), self.assertRaises(ValueError):
                self.alice.save_exception(OccurrenceException(lesson_id, day, is_cancelled=True))
        with self.assertRaises(ValueError):
            self.alice.save_exception(OccurrenceException(lesson_id, "2027-01-03", {"start_time": "13:00"}))
        self.assertEqual(self.alice.get_version(), version)
        self.assertEqual(self.alice.list_exceptions("2026-12-01", "2027-04-01"), [])

    def test_no_exception_for_single_or_deleted_lesson(self):
        single = LessonDefinition("Algorithms", "10:00", "12:00", "once", "2026-12-27", "2026-12-27")
        single_id = self.alice.create_lesson(single)
        weekly_id = self.alice.create_lesson(make_lesson())
        self.db.records[("users", "alice", "scheduleLessons", weekly_id)]["is_deleted"] = True
        for lesson_id in (single_id, weekly_id, "missing"):
            with self.subTest(lesson_id=lesson_id), self.assertRaises(ValueError):
                self.alice.save_exception(OccurrenceException(lesson_id, "2026-12-27", is_cancelled=True))

    @patch("app.schedule_store._run_read_transaction", side_effect=lambda transaction, read: read(transaction))
    def test_snapshot_contains_only_relevant_active_definitions_and_exceptions(self, run_transaction):
        lesson_id = self.alice.create_lesson(make_lesson())
        deleted_id = self.alice.create_lesson(make_lesson())
        old = LessonDefinition("Old", "10:00", "12:00", "once", "2026-12-27", "2026-12-27")
        self.alice.create_lesson(old)
        self.bob.create_lesson(make_lesson())
        self.alice.save_exception(OccurrenceException(lesson_id, "2027-01-03", {"room": "402"}))
        self.alice.save_exception(OccurrenceException(lesson_id, "2027-01-17", is_cancelled=True))
        self.alice.save_exception(OccurrenceException(deleted_id, "2027-01-03", is_cancelled=True))
        self.db.records[("users", "alice", "scheduleLessons", deleted_id)]["is_deleted"] = True

        snapshot = self.alice.read_snapshot("2027-01-03", "2027-01-10")

        self.assertEqual(snapshot.schedule_version, self.alice.get_version())
        self.assertEqual([stored.id for stored in snapshot.lessons], [lesson_id])
        self.assertEqual([(item.lesson_id, item.date) for item in snapshot.exceptions], [(lesson_id, "2027-01-03")])
        self.assertTrue(self.db.transactions[0].read_only)
        run_transaction.assert_called_once()

    @patch("app.schedule_store._run_read_transaction", side_effect=lambda transaction, read: read(transaction))
    def test_empty_snapshot_and_invalid_range(self, run_transaction):
        snapshot = self.alice.read_snapshot("2027-01-03", "2027-01-03")
        self.assertEqual((snapshot.schedule_version, snapshot.lessons, snapshot.exceptions), ("0", [], []))
        for start, end in (("2027-01-10", "2027-01-03"), ("2027-02-30", "2027-03-01")):
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                self.alice.read_snapshot(start, end)
        self.assertEqual(len(self.db.transactions), 1)
        run_transaction.assert_called_once()

    @patch("app.schedule_store._run_read_transaction", side_effect=lambda transaction, read: read(transaction))
    def test_snapshot_does_not_mix_concurrent_writes(self, run_transaction):
        lesson_id = self.alice.create_lesson(make_lesson())
        version_before = self.alice.get_version()
        original_list = self.alice.list_lessons

        def write_before_reading_lessons(*, transaction=None):
            self.alice.create_lesson(make_lesson())
            self.alice.save_exception(OccurrenceException(lesson_id, "2027-01-03", is_cancelled=True))
            return original_list(transaction=transaction)

        with patch.object(self.alice, "list_lessons", side_effect=write_before_reading_lessons):
            snapshot = self.alice.read_snapshot("2027-01-03", "2027-01-03")

        self.assertEqual(snapshot.schedule_version, version_before)
        self.assertEqual([stored.id for stored in snapshot.lessons], [lesson_id])
        self.assertEqual(snapshot.exceptions, [])
        self.assertNotEqual(self.alice.get_version(), version_before)
        self.assertEqual(len(self.alice.list_lessons()), 2)
        self.assertEqual(len(self.alice.list_exceptions("2027-01-03", "2027-01-03")), 1)

    @patch("app.schedule_store._run_read_transaction", side_effect=RuntimeError("database unavailable"))
    def test_snapshot_read_failure_is_not_returned_as_empty(self, run_transaction):
        with self.assertRaisesRegex(RuntimeError, "database unavailable"):
            self.alice.read_snapshot("2027-01-03", "2027-01-03")

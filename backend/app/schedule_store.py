"""Firestore persistence for the authenticated user's schedule (AB#150)."""

from dataclasses import dataclass
from uuid import uuid4

from app.schedule_models import LessonDefinition, OccurrenceException, _parse_date


@dataclass
class StoredLesson:
    """A lesson definition with its stable Firestore document ID."""

    id: str
    lesson: LessonDefinition
    is_deleted: bool = False


@dataclass
class ScheduleSnapshot:
    """Stored schedule data read from one consistent database snapshot."""

    schedule_version: str
    lessons: list[StoredLesson]
    exceptions: list[OccurrenceException]


def _run_read_transaction(transaction, callback):
    """Run the reads in a Firestore-managed transaction without any writes."""
    from google.cloud.firestore import transactional

    return transactional(callback)(transaction)


class ScheduleStore:
    """Access one user's data; the server supplies the verified Firebase UID."""

    def __init__(self, db, user_id: str):
        if not isinstance(user_id, str) or not user_id or "/" in user_id:
            raise ValueError("Invalid user ID")
        self.db = db
        user = db.collection("users").document(user_id)
        self.lessons = user.collection("scheduleLessons")
        self.exceptions = user.collection("scheduleExceptions")
        self.metadata = user.collection("scheduleMetadata").document("current")

    def create_lesson(self, lesson: LessonDefinition) -> str:
        """Persist one validated series and change the version atomically.

        This is a storage primitive, not a public API operation. The save service
        must enforce conflict checks and request deduplication transactionally.
        """
        fields = LessonDefinition(**lesson.to_dict()).to_dict()
        document = self.lessons.document()
        batch = self.db.batch()
        batch.create(document, {**fields, "is_deleted": False})
        batch.set(self.metadata, {"schedule_version": uuid4().hex}, merge=True)
        batch.commit()
        return document.id

    @staticmethod
    def _read_document(document) -> StoredLesson:
        """Convert an existing Firestore snapshot to a validated Python record."""
        fields = document.to_dict()
        is_deleted = fields.pop("is_deleted", False)
        if type(is_deleted) is not bool:
            raise ValueError("Invalid deletion flag")
        return StoredLesson(document.id, LessonDefinition(**fields), is_deleted)

    def get_lesson(self, lesson_id: str) -> StoredLesson | None:
        """Find an active lesson in this user's collection only."""
        if not isinstance(lesson_id, str) or not lesson_id or "/" in lesson_id:
            raise ValueError("Invalid lesson ID")
        document = self.lessons.document(lesson_id).get()
        if not document.exists:
            return None
        lesson = self._read_document(document)
        return None if lesson.is_deleted else lesson

    def list_lessons(self, *, transaction=None) -> list[StoredLesson]:
        """Read active stored definitions, not expanded weekly occurrences."""
        lessons = [self._read_document(doc) for doc in self.lessons.stream(transaction=transaction)]
        return [lesson for lesson in lessons if not lesson.is_deleted]

    def _exception_document(self, lesson_id: str, occurrence_date: str):
        """Use one stable document ID per lesson and original occurrence date."""
        if not isinstance(lesson_id, str) or not lesson_id or "/" in lesson_id:
            raise ValueError("Invalid lesson ID")
        _parse_date(occurrence_date)
        return self.exceptions.document(f"{lesson_id}:{occurrence_date}")

    def save_exception(self, exception: OccurrenceException) -> None:
        """Replace an occurrence's complete exception and update the version.

        The caller must merge existing overrides when handling a partial PATCH.
        Conflict checks and concurrent series/occurrence edits belong to the
        transactional edit service, not this storage primitive.
        """
        exception = OccurrenceException(**exception.to_dict())
        stored = self.get_lesson(exception.lesson_id)
        if stored is None:
            raise ValueError("Lesson not found")
        updated = exception.apply_to(stored.lesson).to_dict()
        exception.changes = {key: updated[key] for key in exception.changes}

        document = self._exception_document(exception.lesson_id, exception.date)
        batch = self.db.batch()
        batch.set(document, exception.to_dict())
        batch.set(self.metadata, {"schedule_version": uuid4().hex}, merge=True)
        batch.commit()

    def get_exception(self, lesson_id: str, occurrence_date: str) -> OccurrenceException | None:
        """Read the saved exception for one occurrence, if it exists."""
        document = self._exception_document(lesson_id, occurrence_date).get()
        return OccurrenceException(**document.to_dict()) if document.exists else None

    def list_exceptions(self, start_date: str, end_date: str, *, transaction=None) -> list[OccurrenceException]:
        """Read only exceptions in an inclusive date range for this user."""
        if _parse_date(start_date) > _parse_date(end_date):
            raise ValueError("Invalid date range")
        query = self.exceptions.where("date", ">=", start_date).where("date", "<=", end_date)
        return [OccurrenceException(**doc.to_dict()) for doc in query.stream(transaction=transaction)]

    def get_version(self, *, transaction=None) -> str:
        """Read the current version; a new user starts with version '0'."""
        document = self.metadata.get(transaction=transaction)
        return document.to_dict()["schedule_version"] if document.exists else "0"

    def read_snapshot(self, start_date: str, end_date: str) -> ScheduleSnapshot:
        """Read the version, relevant definitions and exceptions together.

        The inclusive date range limits the definitions and exceptions returned.
        Weekly occurrences are not expanded here; that belongs to AB#151.
        """
        if _parse_date(start_date) > _parse_date(end_date):
            raise ValueError("Invalid date range")

        def read(transaction):
            version = self.get_version(transaction=transaction)
            lessons = [
                stored for stored in self.list_lessons(transaction=transaction)
                if stored.lesson.first_date <= end_date and stored.lesson.until_date >= start_date
            ]
            lesson_ids = {stored.id for stored in lessons}
            exceptions = [
                exception for exception in self.list_exceptions(start_date, end_date, transaction=transaction)
                if exception.lesson_id in lesson_ids
            ]
            return ScheduleSnapshot(version, lessons, exceptions)

        return _run_read_transaction(self.db.transaction(read_only=True), read)

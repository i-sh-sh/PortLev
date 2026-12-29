"""Bounded, user-scoped maintenance after the calendar response is sent (AB#108)."""
import logging
from datetime import date, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from google.cloud import firestore

from app.schedule_store import ScheduleStore

RETENTION_DAYS = 30
MAX_CLEANUP_DELETES = 400  # Leave room for the metadata write in a Firestore transaction.
log = logging.getLogger(__name__)


def cleanup_expired_lessons(db, user_id: str, today: date) -> int:
    """Delete expired definitions and their exceptions, at most once per local day.

    Eligibility is checked inside the transaction, so a concurrent extension of a
    series is retried against the new end date. Active weekly templates are kept.
    Very large histories are cleaned over subsequent days, within the write budget.
    """
    store = ScheduleStore(db, user_id)
    cutoff = (today - timedelta(days=RETENTION_DAYS)).isoformat()

    @firestore.transactional
    def clean(transaction):
        metadata = store.metadata.get(transaction=transaction)
        fields = metadata.to_dict() if metadata.exists else {}
        if fields.get('last_cleanup_date', '') >= today.isoformat():
            return 0
        candidates = store.lessons.where('until_date', '<=', cutoff).stream(transaction=transaction)
        deletions = []
        for candidate in candidates:
            remaining = MAX_CLEANUP_DELETES - len(deletions)
            if remaining <= 0:
                break
            # Read every affected document before issuing any transaction writes.
            exceptions = list(store.exceptions.where('lesson_id', '==', candidate.id).stream(transaction=transaction))
            if len(exceptions) + 1 > remaining:
                deletions.extend(store.exceptions.document(item.id) for item in exceptions[:remaining])
                break  # Keep the definition until all its exceptions can be removed.
            deletions.extend(store.exceptions.document(item.id) for item in exceptions)
            deletions.append(store.lessons.document(candidate.id))
        for document in deletions:
            transaction.delete(document)
        transaction.set(store.metadata, {
            'last_cleanup_date': today.isoformat(),
            'schedule_version': uuid4().hex if deletions else fields.get('schedule_version', '0'),
        }, merge=True)
        return len(deletions)

    return clean(db.transaction())


def run_schedule_cleanup(db, user_id: str) -> None:
    """Maintenance failure must never turn a loaded calendar into a failed request."""
    try:
        cleanup_expired_lessons(db, user_id, datetime.now(ZoneInfo('Asia/Jerusalem')).date())
    except Exception:
        log.warning('Schedule cleanup failed; maintenance will retry on a later calendar visit.')

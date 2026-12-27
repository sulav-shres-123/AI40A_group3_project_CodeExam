"""Claiming queued submissions, and putting them back (US-20).

The worker asks the queue for its next job here. SELECT ... FOR UPDATE SKIP LOCKED makes
that safe with several workers running at once: each row is locked by the worker that took
it, and the others skip it instead of waiting, so no submission is graded twice.
"""
from datetime import timedelta

from app.database import get_db
from app.services import clock

STALE_MINUTES = 10


def claim_one(db=None):
    """Claim the oldest queued submission and return its id, or None if the queue is empty.

    The SELECT and the UPDATE share one transaction, so the row stays locked from the
    moment it is picked until the claim is committed.
    """
    db = db or get_db()
    with db.transaction():
        row = db.fetch_one(
            "SELECT id FROM submissions WHERE status = 'queued'"
            " ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED")
        if row is None:
            return None
        db.execute(
            "UPDATE submissions SET status = 'running', claimed_at = %s,"
            " attempts = attempts + 1 WHERE id = %s",
            (clock.now(), row["id"]))
        return row["id"]


def has_work():
    """True if anything is waiting. Reads only the queue index, never the submissions."""
    return get_db().fetch_one(
        "SELECT 1 AS found FROM submissions WHERE status = 'queued' LIMIT 1") is not None


def requeue(submission_id):
    """Put a claimed row back in the queue after a retryable failure.
    attempts is kept, so a row that keeps failing still reaches the limit."""
    db = get_db()
    with db.transaction():
        db.execute(
            "UPDATE submissions SET status = 'queued', claimed_at = NULL WHERE id = %s",
            (submission_id,))


def fail(submission_id, message):
    """Stop retrying. The score stays NULL: a system fault is never stored as 0."""
    db = get_db()
    with db.transaction():
        db.execute(
            "UPDATE submissions SET status = 'error', error_message = %s WHERE id = %s",
            (message, submission_id))


def reclaim_stale(older_than_minutes=STALE_MINUTES):
    """A worker that died mid-grade leaves a row 'running' forever. Put it back.

    Only rows idle for longer than the boundary move, so a slow grade that is still going
    is never stolen from the worker doing it.
    """
    boundary = clock.now() - timedelta(minutes=older_than_minutes)
    db = get_db()
    with db.transaction():
        db.execute(
            "UPDATE submissions SET status = 'queued', claimed_at = NULL"
            " WHERE status = 'running' AND claimed_at < %s", (boundary,))

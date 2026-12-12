"""Claiming queued submissions (US-20).

The worker asks the queue for its next job here. SELECT ... FOR UPDATE SKIP LOCKED makes
that safe with several workers running at once: each row is locked by the worker that took
it, and the others skip it instead of waiting, so no submission is graded twice.
"""
from app.database import get_db
from app.services import clock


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

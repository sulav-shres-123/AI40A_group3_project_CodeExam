"""Finalising expired sessions and auto-submitting saved code (US-19).

The worker runs this on every pass, so a session is closed and its latest code queued even when
the student's browser is closed. The student's own pages run it too, for that one student, so
a timed-out exam never sits on the dashboard as "In progress" while the worker is down.
Grading still needs the worker. Session rows are locked with SKIP LOCKED, so two callers never
handle the same session twice.
"""
from app.database import get_db
from app.models.code_snapshot import CodeSnapshot
from app.models.question import Question
from app.services import clock

BATCH = 50


def queue_latest_snapshots(db, session_id, exam_id, now):
    """Queue the newest saved code for every question of the exam that has none submitted."""
    for question in Question.list_for_exam(exam_id):
        already = db.fetch_one(
            "SELECT 1 AS found FROM submissions"
            " WHERE session_id = %s AND question_id = %s LIMIT 1",
            (session_id, question.id))
        if already:
            continue      # the last real submission stands
        snapshot = CodeSnapshot.latest_for(session_id, question.id)
        if snapshot is None:
            continue      # never saved this one: nothing to submit
        db.execute(
            "INSERT INTO submissions (session_id, question_id, code, submitted_at,"
            " auto_submitted, status) VALUES (%s, %s, %s, %s, 1, 'queued')",
            (session_id, question.id, snapshot.code, now))


def finalise_expired(student_id=None):
    """Close every active session whose deadline has passed (only this student's, if given).
    Returns how many were closed.

    Idempotent: a closed session is no longer active, so a second sweep queues nothing.
    """
    now = clock.now()
    db = get_db()
    sql = "SELECT id, exam_id FROM exam_sessions WHERE status = 'active' AND deadline_at <= %s"
    params = [now]
    if student_id is not None:
        sql += " AND student_id = %s"
        params.append(student_id)
    sql += " ORDER BY id LIMIT %s FOR UPDATE SKIP LOCKED"
    params.append(BATCH)
    with db.transaction():
        sessions = db.fetch_all(sql, tuple(params))
        for session in sessions:
            queue_latest_snapshots(db, session["id"], session["exam_id"], now)
            db.execute(
                "UPDATE exam_sessions SET status = 'submitted', submitted_at = %s"
                " WHERE id = %s AND status = 'active'",
                (now, session["id"]))
    return len(sessions)

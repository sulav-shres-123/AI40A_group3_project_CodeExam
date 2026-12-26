"""Exam sessions: the deadline rule and starting an exam (US-12).

The server sets every time here with clock.now(). Nothing the browser sends is used.
"""
from datetime import timedelta

import pymysql

from app.models.code_snapshot import CodeSnapshot
from app.models.exam_session import ExamSession
from app.services import clock

DUPLICATE_KEY = 1062   # MySQL error code for a UNIQUE key clash

NOT_OPEN_YET = "This exam hasn't opened yet."
CLOSED = "This exam has closed."
ALREADY_IN_EXAM = "You already have an exam in progress. Finish it before starting another."
ALREADY_SUBMITTED = "You've already submitted this exam."
TIME_OVER = "Your time for this exam has ended."
SESSION_NOT_FOUND = "Session not found."
NOT_YOUR_SESSION = "This isn't your session."
SESSION_ENDED = "This exam session has ended."
TIME_IS_UP = "Time is up."


class SessionRefused(Exception):
    """Starting is not allowed in the current state (the API answers 409)."""

    def __init__(self, message, status=409):
        super().__init__(message)
        self.message = message
        self.status = status


def compute_deadline(started_at, duration_minutes, multiplier=1, extra_minutes=0,
                     closes_at=None):
    """deadline = min(start + duration x multiplier + extra minutes, exam close time).

    Pure function: US-09 (time extensions) reuses it to recalculate a deadline.
    """
    minutes = float(duration_minutes) * float(multiplier) + float(extra_minutes)
    deadline = started_at + timedelta(minutes=minutes)
    return min(deadline, closes_at) if closes_at else deadline


def seconds_left(session, now):
    """Whole seconds until the deadline, never negative."""
    return max(0, int((session.deadline_at - now).total_seconds()))


def exam_state(exam, session, now):
    """What the student sees for this exam right now. The first rule that matches wins:
    submitted > in_progress > upcoming > closed > open."""
    if session is not None and session.status in ("submitted", "expired"):
        return "submitted"
    if session is not None and session.status == "active":
        return "in_progress"
    if exam.opens_at is not None and now < exam.opens_at:
        return "upcoming"
    if exam.closes_at is not None and now >= exam.closes_at:
        return "closed"
    return "open"


def _existing_or_resume(session, now):
    """Resume an active session before its deadline (US-17), or refuse a closed one.

    A submitted session keeps ALREADY_SUBMITTED; an expired session or one past its
    deadline keeps TIME_OVER. An active session before the deadline is returned as-is:
    its started_at and deadline_at are never touched.
    """
    if session.status == "submitted":
        raise SessionRefused(ALREADY_SUBMITTED)
    if session.status == "expired" or now >= session.deadline_at:
        raise SessionRefused(TIME_OVER)
    return session


def start_session(exam, student_id):
    """Start the student's session, or resume it if it is already running (US-17).

    Returns (session, created). created is True only for a brand new row; resuming an
    active session returns (session, False) with the original deadline untouched.

    The caller must already have run check_student_access. Raises SessionRefused (409)
    before the open time, at or after the close time, if the student has submitted, if
    their session has expired or run out of time, or if another exam is still in
    progress: one student sits one exam at a time.
    """
    now = clock.now()
    existing = ExamSession.find_for(exam.id, student_id)
    if existing is not None:
        return _existing_or_resume(existing, now), False

    if exam.opens_at is not None and now < exam.opens_at:
        raise SessionRefused(NOT_OPEN_YET)
    if exam.closes_at is not None and now >= exam.closes_at:
        raise SessionRefused(CLOSED)

    busy = [session for session in ExamSession.active_for_student(student_id, now)
            if session.exam_id != exam.id]
    if busy:
        raise SessionRefused(ALREADY_IN_EXAM)

    # Extra time the teacher set before the student started (US-09) applies from the start.
    from app.models.exam_accommodation import ExamAccommodation
    planned = ExamAccommodation.find_for(exam.id, student_id)
    multiplier = float(planned.time_multiplier) if planned else 1
    extra = int(planned.extra_minutes) if planned else 0
    deadline = compute_deadline(now, exam.duration_minutes, multiplier, extra, exam.closes_at)
    try:
        return ExamSession.create(exam.id, student_id, now, deadline, multiplier, extra), True
    except pymysql.err.IntegrityError as clash:
        if clash.args[0] != DUPLICATE_KEY:
            raise
        # Another tab won the race: resume its session if it is still valid, else refuse.
        return _existing_or_resume(ExamSession.find_for(exam.id, student_id), now), False


def require_active_session(session_id, student_id):
    """Return the student's own session if they may still work in it; otherwise raise
    SessionRefused with the status the API should answer.

    Shared by every in-exam endpoint (US-13 questions, US-15 run, US-16 save, US-18 submit):
    - 404 if the session doesn't exist
    - 403 if it belongs to another student
    - 409 if it is no longer active (submitted or expired)
    - 409 if the server clock has reached deadline_at. The status is NOT changed here:
      US-19 auto-submits at the deadline.
    """
    session = ExamSession.find_by_id(session_id)
    if session is None:
        raise SessionRefused(SESSION_NOT_FOUND, status=404)
    if session.student_id != student_id:
        raise SessionRefused(NOT_YOUR_SESSION, status=403)
    if session.status != "active":
        raise SessionRefused(SESSION_ENDED)
    if clock.now() >= session.deadline_at:
        raise SessionRefused(TIME_IS_UP)
    return session


def lock_active_session(db, session_id):
    """Inside a transaction, just before saving an answer: hold the session row, and refuse if
    it has ended since require_active_session() looked (SessionRefused, 409).

    Two requests, or a request and the deadline sweep, may reach this point together. The row
    lock lets one through at a time, so the second sees that the session is already closed.
    """
    row = db.fetch_one("SELECT status FROM exam_sessions WHERE id = %s FOR UPDATE", (session_id,))
    if row is None or row["status"] != "active":
        raise SessionRefused(SESSION_ENDED)


def question_status(session, question):
    """Where the student is with this question, for the exam sidebar (US-13).

    A submission in this session means "submitted" (US-18). Saved code without a
    submission is US-16's "in_progress".
    """
    from app.models.submission import Submission

    if Submission.exists_for(session.id, question.id):
        return "submitted"
    if CodeSnapshot.exists_for(session.id, question.id):
        return "in_progress"
    return "not_started"

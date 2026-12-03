"""Exam sessions: the deadline rule and starting an exam (US-12).

The server sets every time here with clock.now(). Nothing the browser sends is used.
"""
from datetime import timedelta

import pymysql

from app.models.exam_session import ExamSession
from app.services import clock

DUPLICATE_KEY = 1062   # MySQL error code for a UNIQUE key clash

NOT_OPEN_YET = "This exam hasn't opened yet."
CLOSED = "This exam has closed."
ALREADY_SUBMITTED = "You've already submitted this exam."
TIME_OVER = "Your time for this exam has ended."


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


def _existing_or_refuse(session):
    """An active session is returned as it is (no new row, no extra time)."""
    if session.status == "submitted":
        raise SessionRefused(ALREADY_SUBMITTED)
    if session.status == "expired":
        raise SessionRefused(TIME_OVER)
    return session


def start_session(exam, student_id):
    """Start (or resume) the student's session. Returns (session, created).

    The caller must already have run check_student_access. Raises SessionRefused (409)
    before the open time, at or after the close time, or if the student has submitted.
    """
    existing = ExamSession.find_for(exam.id, student_id)
    if existing is not None:
        return _existing_or_refuse(existing), False

    now = clock.now()
    if exam.opens_at is not None and now < exam.opens_at:
        raise SessionRefused(NOT_OPEN_YET)
    if exam.closes_at is not None and now >= exam.closes_at:
        raise SessionRefused(CLOSED)

    deadline = compute_deadline(now, exam.duration_minutes, 1, 0, exam.closes_at)
    try:
        return ExamSession.create(exam.id, student_id, now, deadline), True
    except pymysql.err.IntegrityError as clash:
        if clash.args[0] != DUPLICATE_KEY:
            raise
        # Another tab started the exam at the same moment: use that session.
        return _existing_or_refuse(ExamSession.find_for(exam.id, student_id)), False

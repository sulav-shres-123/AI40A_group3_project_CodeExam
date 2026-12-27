"""Submitting answers for an exam session (US-18).

The browser sends code; the server decides the time, validates that every question belongs
to the session's exam, and marks the session submitted. Nothing in the request can set the
status or the submission time.
"""
from app.models.question import Question
from app.models.submission import Submission
from app.services import clock
from app.services.sessions import SessionRefused, lock_active_session

MAX_CODE_LENGTH = 200_000


class SubmissionError(Exception):
    """The answers in the request are invalid (the API answers 400)."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


def _parse_answers(answers, question_ids):
    """Validate the request body and return {question_id: code} with the last code winning."""
    if not isinstance(answers, list):
        raise SubmissionError("answers must be a list.")
    parsed = {}
    for answer in answers:
        if not isinstance(answer, dict):
            raise SubmissionError("Each answer must be an object.")
        question_id = answer.get("question_id")
        code = answer.get("code")
        if isinstance(question_id, bool) or not isinstance(question_id, int):
            raise SubmissionError("Each answer needs a numeric question_id.")
        if not isinstance(code, str):
            raise SubmissionError("Each answer needs code as text.")
        if len(code) > MAX_CODE_LENGTH:
            raise SubmissionError("That code is too long to submit.")
        if question_id not in question_ids:
            raise SubmissionError("That question is not part of this exam.")
        parsed[question_id] = code
    return parsed


def _lock(db, session):
    try:
        lock_active_session(db, session.id)
    except SessionRefused as refused:
        raise SubmissionError(refused.message, status=refused.status) from refused


def submit_answers(session, answers):
    """Save the latest code for each question in this session. Returns the new rows."""
    question_ids = {question.id for question in Question.list_for_exam(session.exam_id)}
    parsed = _parse_answers(answers, question_ids)
    now = clock.now()
    db = session.db()
    with db.transaction():
        _lock(db, session)
        return [Submission.create(session.id, question_id, code, now)
                for question_id, code in parsed.items()]


def submit_exam(session, answers):
    """Save every answer and end the session together (US-18).

    "Submit Exam submits unsubmitted questions with their latest saved code, then ends the
    session": the code sent here is submitted, and any question that was neither sent nor
    submitted before gets its latest auto-saved code (as the US-19 timeout does). A question
    never touched has nothing to submit and scores 0. The answers and the status change
    commit as one transaction: a failure leaves the session active and nothing half-saved.
    """
    from app.services.auto_submit import queue_latest_snapshots

    question_ids = {question.id for question in Question.list_for_exam(session.exam_id)}
    parsed = _parse_answers(answers, question_ids)
    now = clock.now()
    db = session.db()
    with db.transaction():
        _lock(db, session)
        saved = [Submission.create(session.id, question_id, code, now)
                 for question_id, code in parsed.items()]
        queue_latest_snapshots(db, session.id, session.exam_id, now)
        db.execute(
            """UPDATE exam_sessions SET status = 'submitted', submitted_at = %s
               WHERE id = %s""",
            (now, session.id))
    return saved, now

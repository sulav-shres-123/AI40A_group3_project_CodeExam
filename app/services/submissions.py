"""Submitting answers for an exam session (US-18).

The browser sends code; the server decides the time, validates that every question belongs
to the session's exam, and marks the session submitted. Nothing in the request can set the
status or the submission time.
"""
from app.models.question import Question
from app.models.submission import Submission
from app.services import clock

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


def submit_answers(session, answers):
    """Save the latest code for each question in this session. Returns the new rows."""
    question_ids = {question.id for question in Question.list_for_exam(session.exam_id)}
    parsed = _parse_answers(answers, question_ids)
    now = clock.now()
    return [Submission.create(session.id, question_id, code, now)
            for question_id, code in parsed.items()]


def _open_questions(session):
    """Questions the student has not submitted one by one yet, numbered 1..N."""
    questions = Question.list_for_exam(session.exam_id)
    return [(number, question) for number, question in enumerate(questions, start=1)
            if not Submission.exists_for(session.id, question.id)]


def submit_exam(session, answers):
    """Save every answer and end the session together (US-18).

    Every question must be submitted on its own first: the exam cannot be ended while a
    question is still open. The answers and the status change commit as one transaction:
    a failure leaves the session active and nothing half-saved.
    """
    question_ids = {question.id for question in Question.list_for_exam(session.exam_id)}
    parsed = _parse_answers(answers, question_ids)
    open_questions = _open_questions(session)
    if open_questions:
        still_open = ", ".join(f"Q{number} ({question.title})"
                               for number, question in open_questions)
        raise SubmissionError(
            "Submit every question before ending the exam. Still open: " + still_open + ".",
            status=409)
    now = clock.now()
    db = session.db()
    with db.transaction():
        saved = [Submission.create(session.id, question_id, code, now)
                 for question_id, code in parsed.items()]
        db.execute(
            """UPDATE exam_sessions SET status = 'submitted', submitted_at = %s
               WHERE id = %s""",
            (now, session.id))
    return saved, now

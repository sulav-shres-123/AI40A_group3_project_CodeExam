"""Submission model: one row of the submissions table (US-20 queue for grading).

The API only inserts a queued row; the worker claims, grades and updates it. Student-facing
code reads only to_student_dict(), so the code and internal errors never leave the server.
"""
from app.models.base_model import BaseModel
from app.services import clock

STATUSES = ("queued", "running", "graded", "error")


class Submission(BaseModel):
    STATUSES = STATUSES

    def __init__(self, id, session_id, question_id, code, submitted_at, auto_submitted, status,
                 auto_score, tests_passed, tests_total, attempts, claimed_at, graded_at,
                 error_message):
        self.id = id
        self.session_id = session_id
        self.question_id = question_id
        self.code = code
        self.submitted_at = submitted_at
        self.auto_submitted = bool(auto_submitted)
        self.status = status
        self.auto_score = auto_score
        self.tests_passed = tests_passed
        self.tests_total = tests_total
        self.attempts = attempts
        self.claimed_at = claimed_at
        self.graded_at = graded_at
        self.error_message = error_message

    @classmethod
    def from_row(cls, row):
        if row is None:
            return None
        return cls(row["id"], row["session_id"], row["question_id"], row["code"],
                   row["submitted_at"], row["auto_submitted"], row["status"], row["auto_score"],
                   row["tests_passed"], row["tests_total"], row["attempts"], row["claimed_at"],
                   row["graded_at"], row["error_message"])

    @classmethod
    def find_by_id(cls, submission_id):
        return cls.from_row(cls.db().fetch_one(
            "SELECT * FROM submissions WHERE id = %s", (submission_id,)))

    @classmethod
    def create_queued(cls, session_id, question_id, code, auto_submitted=False):
        """Insert the row the worker will find. submitted_at is always the server clock."""
        db = cls.db()
        with db.transaction():
            new_id = db.execute(
                """
                INSERT INTO submissions (session_id, question_id, code, submitted_at,
                                         auto_submitted, status)
                VALUES (%s, %s, %s, %s, %s, 'queued')
                """,
                (session_id, question_id, code, clock.now(), int(bool(auto_submitted))))
        return cls.find_by_id(new_id)

    @classmethod
    def find_open_for(cls, session_id, question_id):
        """The submission still queued or being graded for this pair, or None."""
        return cls.from_row(cls.db().fetch_one(
            """
            SELECT * FROM submissions
            WHERE session_id = %s AND question_id = %s AND status IN ('queued', 'running')
            ORDER BY id DESC LIMIT 1
            """,
            (session_id, question_id)))

    @classmethod
    def find_latest(cls, session_id, question_id):
        return cls.from_row(cls.db().fetch_one(
            """
            SELECT * FROM submissions WHERE session_id = %s AND question_id = %s
            ORDER BY id DESC LIMIT 1
            """,
            (session_id, question_id)))

    def to_dict(self):
        """Worker view: the queue state without the submitted code."""
        return {
            "id": self.id,
            "session_id": self.session_id,
            "question_id": self.question_id,
            "submitted_at": self.iso(self.submitted_at),
            "auto_submitted": self.auto_submitted,
            "status": self.status,
            "auto_score": float(self.auto_score) if self.auto_score is not None else None,
            "tests_passed": self.tests_passed,
            "tests_total": self.tests_total,
            "attempts": self.attempts,
            "claimed_at": self.iso(self.claimed_at),
            "graded_at": self.iso(self.graded_at),
        }

    def to_student_dict(self):
        """The only view a student receives: no code, no internal error text."""
        return {
            "id": self.id,
            "question_id": self.question_id,
            "status": self.status,
            "auto_submitted": self.auto_submitted,
            "auto_score": float(self.auto_score) if self.auto_score is not None else None,
            "tests_passed": self.tests_passed,
            "tests_total": self.tests_total,
            "submitted_at": self.iso(self.submitted_at),
        }

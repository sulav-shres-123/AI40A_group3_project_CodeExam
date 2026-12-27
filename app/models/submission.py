"""Submission model: one row of the submissions table.

The latest row per session/question is the final answer (is_final = 1); earlier rows stay for
the audit trail. The API only inserts a queued row (US-20); the worker claims, grades and
updates it. Student-facing code reads only to_student_dict(), so the code and internal
errors never leave the server.
"""
from app.models.base_model import BaseModel
from app.services import clock

STATUSES = ("queued", "running", "graded", "error")


class Submission(BaseModel):
    TABLE = "submissions"
    COLUMNS = ("id", "session_id", "question_id", "code", "submitted_at", "is_final",
               "auto_submitted", "status", "auto_score", "tests_passed", "tests_total",
               "attempts", "claimed_at", "graded_at", "error_message")
    STATUSES = STATUSES

    def __init__(self, id, session_id, question_id, code, submitted_at, is_final,
                 auto_submitted, status, auto_score, tests_passed, tests_total, attempts,
                 claimed_at, graded_at, error_message):
        self.id = id
        self.session_id = session_id
        self.question_id = question_id
        self.code = code
        self.submitted_at = submitted_at
        self.is_final = is_final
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
                   row["submitted_at"], row["is_final"], row["auto_submitted"], row["status"],
                   row["auto_score"], row["tests_passed"], row["tests_total"],
                   row["attempts"], row["claimed_at"], row["graded_at"],
                   row["error_message"])

    @classmethod
    def list_for_session(cls, session_id):
        rows = cls.db().fetch_all(
            "SELECT * FROM submissions WHERE session_id = %s ORDER BY id", (session_id,))
        return [cls.from_row(row) for row in rows]

    @classmethod
    def list_for_session_question(cls, session_id, question_id):
        """All submissions by one student for one question, newest first (US-23)."""
        rows = cls.db().fetch_all(
            """SELECT * FROM submissions
               WHERE session_id = %s AND question_id = %s
               ORDER BY id DESC""", (session_id, question_id))
        return [cls.from_row(row) for row in rows]

    @classmethod
    def find_final_for(cls, session_id, question_id):
        """The answer that counts: the latest final submission for this question."""
        return cls.from_row(cls.db().fetch_one(
            """SELECT * FROM submissions
               WHERE session_id = %s AND question_id = %s AND is_final = 1
               ORDER BY id DESC LIMIT 1""",
            (session_id, question_id)))

    @classmethod
    def exists_for(cls, session_id, question_id):
        row = cls.db().fetch_one(
            "SELECT id FROM submissions WHERE session_id = %s AND question_id = %s LIMIT 1",
            (session_id, question_id))
        return row is not None

    @classmethod
    def create(cls, session_id, question_id, code, submitted_at):
        """Insert a submission and make it the only final one for that question."""
        db = cls.db()
        with db.transaction():
            db.execute(
                """UPDATE submissions SET is_final = 0
                   WHERE session_id = %s AND question_id = %s AND is_final = 1""",
                (session_id, question_id))
            new_id = db.execute(
                """INSERT INTO submissions (session_id, question_id, code, submitted_at,
                                            is_final, status)
                   VALUES (%s, %s, %s, %s, 1, 'queued')""",
                (session_id, question_id, code, submitted_at))
        return cls.find_by_id(new_id)

    @classmethod
    def create_queued(cls, session_id, question_id, code, auto_submitted=False):
        """Insert the row the worker will find, and make it the final answer.
        submitted_at is always the server clock."""
        db = cls.db()
        with db.transaction():
            db.execute(
                """UPDATE submissions SET is_final = 0
                   WHERE session_id = %s AND question_id = %s AND is_final = 1""",
                (session_id, question_id))
            new_id = db.execute(
                """
                INSERT INTO submissions (session_id, question_id, code, submitted_at,
                                         is_final, auto_submitted, status)
                VALUES (%s, %s, %s, %s, 1, %s, 'queued')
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
    def student_names(cls, submission_ids):
        """{submission id: the name of the student who sent it}"""
        ids = sorted({int(item) for item in submission_ids if item is not None})
        if not ids:
            return {}
        marks = ", ".join(["%s"] * len(ids))
        rows = cls.db().fetch_all(
            f"""SELECT s.id, u.name
                FROM submissions s
                JOIN exam_sessions es ON es.id = s.session_id
                JOIN users u ON u.id = es.student_id
                WHERE s.id IN ({marks})""", tuple(ids))
        return {row["id"]: row["name"] for row in rows}

    @classmethod
    def list_final_for_exam(cls, exam_id):
        """Every final submission for an exam, oldest id first (latest id wins)."""
        rows = cls.db().fetch_all(
            """
            SELECT s.*
            FROM submissions s
            JOIN exam_sessions es ON es.id = s.session_id
            WHERE es.exam_id = %s AND s.is_final = 1
            ORDER BY s.id
            """, (exam_id,))
        return [cls.from_row(row) for row in rows]

    @classmethod
    def count_submitted_for_exam(cls, exam_id):
        """{session_id: number of distinct questions answered} for an exam (US-27)."""
        rows = cls.db().fetch_all(
            """
            SELECT s.session_id, COUNT(DISTINCT s.question_id) AS submitted
            FROM submissions s
            JOIN exam_sessions es ON es.id = s.session_id
            WHERE es.exam_id = %s
            GROUP BY s.session_id
            """, (exam_id,))
        return {row["session_id"]: int(row["submitted"]) for row in rows}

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
            "is_final": bool(self.is_final),
            "auto_submitted": self.auto_submitted,
            "status": self.status,
            "auto_score": float(self.auto_score) if self.auto_score is not None else None,
            "tests_passed": self.tests_passed,
            "tests_total": self.tests_total,
            "attempts": self.attempts,
            "claimed_at": self.iso(self.claimed_at),
            "graded_at": self.iso(self.graded_at),
        }

    def to_progress_dict(self):
        """Where the queued submission is in grading, safe to show a student."""
        return {
            "id": self.id,
            "status": self.status,
            "auto_score": float(self.auto_score) if self.auto_score is not None else None,
            "tests_passed": self.tests_passed,
            "tests_total": self.tests_total,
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

"""Submission model: one row of the submissions table (US-18 submit answers)."""
from app.models.base_model import BaseModel

STATUSES = ("queued", "running", "graded")


def _iso(value):
    return value.isoformat() if value is not None else None


class Submission(BaseModel):
    TABLE = "submissions"
    COLUMNS = ("id", "session_id", "question_id", "code", "submitted_at", "is_final",
               "status", "auto_score", "tests_passed", "tests_total")
    STATUSES = STATUSES

    def __init__(self, id, session_id, question_id, code, submitted_at, is_final, status,
                 auto_score, tests_passed, tests_total):
        self.id = id
        self.session_id = session_id
        self.question_id = question_id
        self.code = code
        self.submitted_at = submitted_at
        self.is_final = is_final
        self.status = status
        self.auto_score = auto_score
        self.tests_passed = tests_passed
        self.tests_total = tests_total

    @classmethod
    def from_row(cls, row):
        if row is None:
            return None
        return cls(row["id"], row["session_id"], row["question_id"], row["code"],
                   row["submitted_at"], row["is_final"], row["status"], row["auto_score"],
                   row["tests_passed"], row["tests_total"])

    @classmethod
    def find_by_id(cls, submission_id):
        return cls.from_row(
            cls.db().fetch_one("SELECT * FROM submissions WHERE id = %s", (submission_id,)))

    @classmethod
    def list_for_session(cls, session_id):
        rows = cls.db().fetch_all(
            "SELECT * FROM submissions WHERE session_id = %s ORDER BY id", (session_id,))
        return [cls.from_row(row) for row in rows]

    @classmethod
    def find_final_for(cls, session_id, question_id):
        """The answer that counts: the latest submission for this question in this session."""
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

    def to_dict(self):
        return {
            "id": self.id,
            "question_id": self.question_id,
            "submitted_at": _iso(self.submitted_at),
            "status": self.status,
            "is_final": bool(self.is_final),
        }

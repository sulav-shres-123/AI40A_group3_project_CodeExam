"""ExamSession model: one row of the exam_sessions table (US-12 start exam).

One session per student per exam (unique key uq_session_per_student). started_at and
deadline_at are always set by the server, never taken from the browser.
"""
from app.models.base_model import BaseModel

STATUSES = ("active", "submitted", "expired")


def _iso(value):
    return value.isoformat() if value is not None else None


class ExamSession(BaseModel):
    STATUSES = STATUSES

    def __init__(self, id, exam_id, student_id, started_at, deadline_at, time_multiplier,
                 extra_minutes, status, submitted_at):
        self.id = id
        self.exam_id = exam_id
        self.student_id = student_id
        self.started_at = started_at
        self.deadline_at = deadline_at
        self.time_multiplier = time_multiplier
        self.extra_minutes = extra_minutes
        self.status = status
        self.submitted_at = submitted_at

    @classmethod
    def from_row(cls, row):
        if row is None:
            return None
        return cls(row["id"], row["exam_id"], row["student_id"], row["started_at"],
                   row["deadline_at"], row["time_multiplier"], row["extra_minutes"],
                   row["status"], row["submitted_at"])

    @classmethod
    def find_by_id(cls, session_id):
        return cls.from_row(
            cls.db().fetch_one("SELECT * FROM exam_sessions WHERE id = %s", (session_id,)))

    @classmethod
    def find_for(cls, exam_id, student_id):
        """The student's session for this exam, or None if they haven't started it."""
        return cls.from_row(cls.db().fetch_one(
            "SELECT * FROM exam_sessions WHERE exam_id = %s AND student_id = %s",
            (exam_id, student_id)))

    @classmethod
    def create(cls, exam_id, student_id, started_at, deadline_at):
        """Insert a new active session. Raises pymysql IntegrityError (1062) if the student
        already has one for this exam; app/services/sessions.py handles that."""
        db = cls.db()
        with db.transaction():
            new_id = db.execute(
                """
                INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at)
                VALUES (%s, %s, %s, %s)
                """,
                (exam_id, student_id, started_at, deadline_at))
        return cls.find_by_id(new_id)

    def is_owned_by(self, user):
        return user is not None and self.student_id == user.id

    def to_dict(self):
        return {
            "id": self.id,
            "exam_id": self.exam_id,
            "started_at": _iso(self.started_at),
            "deadline_at": _iso(self.deadline_at),
            "status": self.status,
        }

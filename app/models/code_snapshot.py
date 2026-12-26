"""CodeSnapshot: one auto-saved copy of a student's code (US-16).

Append-only: every save inserts a new row and nothing is ever overwritten, so a student who
loses good code can be recovered. saved_at always comes from the server clock.

A snapshot belongs to a session, not directly to a user, so ownership is checked through
the session before this model is used (app/controllers/api/session_question_api.py).
"""
from app.models.base_model import BaseModel


class CodeSnapshot(BaseModel):
    TABLE = "code_snapshots"
    COLUMNS = ("id", "session_id", "question_id", "code", "saved_at")
    ADMIN_OWNS_ALL = False
    DEFAULT_ORDER = "id"

    def __init__(self, id, session_id, question_id, code, saved_at):
        self.id = id
        self.session_id = session_id
        self.question_id = question_id
        self.code = code
        self.saved_at = saved_at

    # from_row, find_by_id: inherited from BaseModel

    @classmethod
    def count_saved_for_exam(cls, exam_id):
        """{session_id: distinct questions with saved code} for an exam (US-27 monitor)."""
        rows = cls.db().fetch_all(
            """
            SELECT cs.session_id, COUNT(DISTINCT cs.question_id) AS saved
            FROM code_snapshots cs
            JOIN exam_sessions es ON es.id = cs.session_id
            WHERE es.exam_id = %s
            GROUP BY cs.session_id
            """, (exam_id,))
        return {row["session_id"]: int(row["saved"]) for row in rows}

    @classmethod
    def create(cls, session_id, question_id, code, saved_at):
        """Insert a new snapshot and return it."""
        return cls.insert(session_id=session_id, question_id=question_id, code=code,
                          saved_at=saved_at)

    @classmethod
    def latest_for(cls, session_id, question_id):
        """The most recent snapshot for this question in this session, or None."""
        return cls.from_row(cls.db().fetch_one(
            "SELECT * FROM code_snapshots WHERE session_id = %s AND question_id = %s"
            " ORDER BY id DESC LIMIT 1", (session_id, question_id)))

    @classmethod
    def exists_for(cls, session_id, question_id):
        return cls.exists_where(session_id=session_id, question_id=question_id)

    def to_dict(self):
        """The reply to a save: when it reached the server, never the code back."""
        return {
            "id": self.id,
            "question_id": self.question_id,
            "saved_at": self.iso(self.saved_at),
        }

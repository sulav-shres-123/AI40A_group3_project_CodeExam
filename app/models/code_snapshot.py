"""CodeSnapshot model: one row of code_snapshots (US-19).

Snapshots are append-only: every save inserts a row and the newest one for a question is
what the expiry sweep auto-submits. The model therefore adds no update or delete of its own.
"""
from app.models.base_model import BaseModel
from app.services import clock


class CodeSnapshot(BaseModel):
    TABLE = "code_snapshots"
    COLUMNS = ("id", "session_id", "question_id", "code", "saved_at")

    def __init__(self, id, session_id, question_id, code, saved_at):
        self.id = id
        self.session_id = session_id
        self.question_id = question_id
        self.code = code
        self.saved_at = saved_at

    @classmethod
    def create(cls, session_id, question_id, code):
        """Store one save. saved_at always comes from the server clock."""
        return cls.insert(session_id=session_id, question_id=question_id, code=code,
                          saved_at=clock.now())

    @classmethod
    def latest_for(cls, session_id, question_id):
        """The most recent save for this question in this session, or None."""
        return cls.from_row(cls.db().fetch_one(
            "SELECT * FROM code_snapshots WHERE session_id = %s AND question_id = %s"
            " ORDER BY id DESC LIMIT 1",
            (session_id, question_id)))

    def to_dict(self):
        return {"code": self.code, "saved_at": self.iso(self.saved_at)}

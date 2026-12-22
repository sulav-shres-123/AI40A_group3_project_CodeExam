"""HomeworkSnapshot model: append-only saved draft code for homework (US-32).

Every auto-save inserts a new row so leaving and returning to homework restores the
student's latest work. Times come from the server clock.
"""
from app.models.base_model import BaseModel
from app.services import clock


class HomeworkSnapshot(BaseModel):
    TABLE = "homework_snapshots"
    COLUMNS = ("id", "homework_id", "student_id", "question_id", "code", "saved_at")
    ADMIN_OWNS_ALL = False
    DEFAULT_ORDER = "id"

    def __init__(self, id, homework_id, student_id, question_id, code, saved_at):
        self.id = id
        self.homework_id = homework_id
        self.student_id = student_id
        self.question_id = question_id
        self.code = code
        self.saved_at = saved_at

    @classmethod
    def create(cls, homework_id, student_id, question_id, code, saved_at=None):
        if saved_at is None:
            saved_at = clock.now()
        return cls.insert(homework_id=homework_id, student_id=student_id,
                          question_id=question_id, code=code, saved_at=saved_at)

    @classmethod
    def latest_for(cls, homework_id, student_id, question_id):
        return cls.from_row(cls.db().fetch_one(
            "SELECT * FROM homework_snapshots"
            " WHERE homework_id = %s AND student_id = %s AND question_id = %s"
            " ORDER BY id DESC LIMIT 1",
            (homework_id, student_id, question_id)))

    def to_dict(self):
        return {
            "id": self.id,
            "homework_id": self.homework_id,
            "question_id": self.question_id,
            "saved_at": self.iso(self.saved_at),
        }

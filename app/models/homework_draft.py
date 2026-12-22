"""HomeworkDraft model: one saved piece of student work per homework question (US-59)."""
from app.models.base_model import BaseModel
from app.services import clock


class HomeworkDraft(BaseModel):
    TABLE = "homework_drafts"
    COLUMNS = ("id", "homework_id", "student_id", "question_id", "code", "saved_at")
    OWNER_COLUMN = "student_id"
    ADMIN_OWNS_ALL = False

    def __init__(self, id, homework_id, student_id, question_id, code, saved_at):
        self.id = id
        self.homework_id = homework_id
        self.student_id = student_id
        self.question_id = question_id
        self.code = code
        self.saved_at = saved_at

    @classmethod
    def save_for(cls, homework_id, student_id, question_id, code, saved_at=None):
        """Insert or replace the saved draft for one student/question."""
        if saved_at is None:
            saved_at = clock.now()
        cls._write(
            """
            INSERT INTO homework_drafts
                (homework_id, student_id, question_id, code, saved_at)
            VALUES (%s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE code = VALUES(code), saved_at = VALUES(saved_at)
            """, (homework_id, student_id, question_id, code, saved_at))
        return cls.find_for(homework_id, student_id, question_id)

    @classmethod
    def find_for(cls, homework_id, student_id, question_id):
        return cls.find_one_where(homework_id=homework_id, student_id=student_id,
                                  question_id=question_id)

    @classmethod
    def for_student_homework(cls, student_id, homework_id):
        """{question_id: draft} for one student's homework."""
        rows = cls.db().fetch_all(
            "SELECT * FROM homework_drafts WHERE student_id = %s AND homework_id = %s",
            (student_id, homework_id))
        return {row["question_id"]: cls.from_row(row) for row in rows}

    def to_dict(self):
        return {
            "id": self.id,
            "homework_id": self.homework_id,
            "question_id": self.question_id,
            "code": self.code,
            "saved_at": self.iso(self.saved_at),
        }

"""PracticeSet model: one teacher-authored practice set (ordered question bundle).

A set with class_id NULL is visible to every student; otherwise only students in that
class can open it. Sets reuse practice questions and attempts, so they never affect marks.
"""
from app.models.base_model import BaseModel
from app.models.practice_set_question import PracticeSetQuestion
from app.models.question import Question


class PracticeSet(BaseModel):
    TABLE = "practice_sets"
    COLUMNS = ("id", "teacher_id", "class_id", "title", "created_at")
    EDITABLE = ("title", "class_id")
    OWNER_COLUMN = "teacher_id"

    def __init__(self, id, teacher_id, class_id, title, created_at=None):
        self.id = id
        self.teacher_id = teacher_id
        self.class_id = class_id
        self.title = title
        self.created_at = created_at

    @classmethod
    def create(cls, teacher_id, title, class_id=None):
        return cls.insert(teacher_id=teacher_id, title=title, class_id=class_id)

    @classmethod
    def list_for_teacher(cls, teacher_id):
        return cls.from_rows(cls.db().fetch_all(
            "SELECT * FROM practice_sets WHERE teacher_id = %s"
            " ORDER BY created_at DESC, id DESC", (teacher_id,)))

    @classmethod
    def list_for_student(cls, student_id):
        """Global sets plus sets assigned to any class the student belongs to."""
        return cls.from_rows(cls.db().fetch_all(
            """
            SELECT DISTINCT ps.*
            FROM practice_sets ps
            LEFT JOIN class_students cs
              ON cs.class_id = ps.class_id AND cs.student_id = %s
            WHERE ps.class_id IS NULL OR cs.student_id IS NOT NULL
            ORDER BY ps.id
            """, (student_id,)))

    def is_available_to_student(self, student_id):
        if self.class_id is None:
            return True
        return self.db().fetch_one(
            "SELECT 1 AS found FROM class_students WHERE class_id = %s AND student_id = %s"
            " LIMIT 1", (self.class_id, student_id)) is not None

    # ---- its questions (the practice_set_questions table) ----
    def question_ids(self):
        rows = self.db().fetch_all(
            "SELECT question_id FROM practice_set_questions WHERE set_id = %s"
            " ORDER BY position, id", (self.id,))
        return [row["question_id"] for row in rows]

    def questions(self):
        """The set's questions in assigned order."""
        rows = self.db().fetch_all(
            """
            SELECT q.*
            FROM practice_set_questions psq
            JOIN questions q ON q.id = psq.question_id
            WHERE psq.set_id = %s
            ORDER BY psq.position, psq.id
            """, (self.id,))
        return Question.from_rows(rows)

    def set_questions(self, question_ids):
        """Replace this set's ordered question list in one transaction."""
        unique = []
        for question_id in question_ids:
            value = int(question_id)
            if value not in unique:
                unique.append(value)
        db = self.db()
        with db.transaction():
            db.execute("DELETE FROM practice_set_questions WHERE set_id = %s", (self.id,))
            for position, question_id in enumerate(unique, start=1):
                PracticeSetQuestion.create(self.id, question_id, position=position)
        return unique

    def add_question(self, question_id, position=None):
        return PracticeSetQuestion.create(self.id, question_id, position=position)

    def to_dict(self):
        return {
            "id": self.id,
            "teacher_id": self.teacher_id,
            "class_id": self.class_id,
            "title": self.title,
            "created_at": self.iso(self.created_at),
        }

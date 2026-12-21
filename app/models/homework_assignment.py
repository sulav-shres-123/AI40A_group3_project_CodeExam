"""HomeworkAssignment model: one row of homework_assignments (US-31/US-32).

Homework is assigned to one class with a soft due date. It has no exam timer: students
attempt it at their own pace and late attempts are accepted and marked as late.
"""
from app.models.base_model import BaseModel
from app.models.homework_question import HomeworkQuestion
from app.models.question import Question
from app.services import clock


class HomeworkAssignment(BaseModel):
    TABLE = "homework_assignments"
    COLUMNS = ("id", "teacher_id", "class_id", "title", "due_at", "created_at")
    EDITABLE = ("title", "due_at", "class_id")
    OWNER_COLUMN = "teacher_id"

    def __init__(self, id, teacher_id, class_id, title, due_at, created_at=None):
        self.id = id
        self.teacher_id = teacher_id
        self.class_id = class_id
        self.title = title
        self.due_at = due_at
        self.created_at = created_at

    @classmethod
    def create(cls, teacher_id, class_id, title, due_at=None):
        return cls.insert(teacher_id=teacher_id, class_id=class_id, title=title,
                          due_at=due_at)

    @classmethod
    def list_for_student(cls, student_id):
        """Homework assigned to any class the student belongs to, soonest due first."""
        return cls.from_rows(cls.db().fetch_all(
            """
            SELECT DISTINCT h.*
            FROM homework_assignments h
            JOIN class_students cs ON cs.class_id = h.class_id
            WHERE cs.student_id = %s
            ORDER BY h.due_at IS NULL, h.due_at, h.id
            """, (student_id,)))

    @classmethod
    def list_for_teacher(cls, teacher_id):
        return cls.from_rows(cls.db().fetch_all(
            "SELECT * FROM homework_assignments WHERE teacher_id = %s"
            " ORDER BY created_at DESC, id DESC", (teacher_id,)))

    def is_assigned_to_student(self, student_id):
        """True only when the student is in this homework's assigned class."""
        return self.db().fetch_one(
            "SELECT 1 AS found FROM class_students WHERE class_id = %s AND student_id = %s"
            " LIMIT 1", (self.class_id, student_id)) is not None

    # ---- its questions (the homework_questions table) ----
    def question_ids(self):
        rows = self.db().fetch_all(
            "SELECT question_id FROM homework_questions WHERE homework_id = %s"
            " ORDER BY position, id", (self.id,))
        return [row["question_id"] for row in rows]

    def questions(self):
        """The homework's questions in assigned order."""
        rows = self.db().fetch_all(
            """
            SELECT q.*
            FROM homework_questions hq
            JOIN questions q ON q.id = hq.question_id
            WHERE hq.homework_id = %s
            ORDER BY hq.position, hq.id
            """, (self.id,))
        return Question.from_rows(rows)

    def set_questions(self, question_ids):
        """Replace this homework's question list in one transaction."""
        unique = []
        for question_id in question_ids:
            value = int(question_id)
            if value not in unique:
                unique.append(value)
        db = self.db()
        with db.transaction():
            db.execute("DELETE FROM homework_questions WHERE homework_id = %s", (self.id,))
            for position, question_id in enumerate(unique, start=1):
                HomeworkQuestion.create(self.id, question_id, position=position)
        return unique

    def add_question(self, question_id, position=None):
        return HomeworkQuestion.create(self.id, question_id, position=position)

    def is_late(self, now=None):
        """Past its soft due date (server clock). None due date is never late."""
        if self.due_at is None:
            return False
        return (now or clock.now()) > self.due_at

    def to_dict(self):
        return {
            "id": self.id,
            "teacher_id": self.teacher_id,
            "class_id": self.class_id,
            "title": self.title,
            "due_at": self.iso(self.due_at),
            "created_at": self.iso(self.created_at),
        }


# A shorter import name used by some callers and templates.
Homework = HomeworkAssignment

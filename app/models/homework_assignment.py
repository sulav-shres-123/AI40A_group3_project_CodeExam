"""HomeworkAssignment model: one row of homework_assignments (US-58/US-59).

Homework is a teacher-owned set of practice questions assigned to one class with a soft
due date. It never creates an exam session or timer.
"""
from app.models.base_model import BaseModel
from app.models.question import Question
from app.services import clock


class HomeworkAssignment(BaseModel):
    TABLE = "homework_assignments"
    COLUMNS = ("id", "teacher_id", "class_id", "title", "due_at", "created_at")
    EDITABLE = ("title", "class_id", "due_at")
    OWNER_COLUMN = "teacher_id"
    ADMIN_OWNS_ALL = False
    DEFAULT_ORDER = "id"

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
    def list_for_teacher(cls, teacher_id):
        rows = cls.db().fetch_all(
            """
            SELECT h.*, c.name AS class_name, c.section AS class_section,
                   (SELECT COUNT(*) FROM homework_questions hq
                    WHERE hq.homework_id = h.id) AS question_count
            FROM homework_assignments h
            JOIN classes c ON c.id = h.class_id
            WHERE h.teacher_id = %s
            ORDER BY h.due_at IS NULL, h.due_at, h.id DESC
            """, (teacher_id,))
        items = []
        for row in rows:
            item = cls.from_row(row)
            item.class_name = row["class_name"]
            item.class_section = row["class_section"]
            item.question_count = int(row["question_count"] or 0)
            items.append(item)
        return items

    @classmethod
    def list_for_student(cls, student_id):
        now = clock.now()
        rows = cls.db().fetch_all(
            """
            SELECT h.*, c.name AS class_name, c.section AS class_section,
                   (SELECT COUNT(*) FROM homework_questions hq
                    WHERE hq.homework_id = h.id) AS question_count
            FROM homework_assignments h
            JOIN classes c ON c.id = h.class_id
            JOIN class_students cs ON cs.class_id = h.class_id
            WHERE cs.student_id = %s
            ORDER BY h.due_at IS NULL, h.due_at, h.id DESC
            """, (student_id,))
        items = []
        for row in rows:
            item = cls.from_row(row)
            item.class_name = row["class_name"]
            item.class_section = row["class_section"]
            item.question_count = int(row["question_count"] or 0)
            item.is_past_due = item.due_at is not None and now > item.due_at
            items.append(item)
        return items

    def is_assigned_to_student(self, student_id):
        return self.db().fetch_one(
            "SELECT 1 AS found FROM class_students WHERE class_id = %s AND student_id = %s",
            (self.class_id, student_id)) is not None

    def is_late(self, now=None):
        if self.due_at is None:
            return False
        return (now or clock.now()) > self.due_at

    def question_ids(self):
        rows = self.db().fetch_all(
            "SELECT question_id FROM homework_questions WHERE homework_id = %s"
            " ORDER BY position, id", (self.id,))
        return [row["question_id"] for row in rows]

    def questions(self):
        rows = self.db().fetch_all(
            """
            SELECT q.*
            FROM homework_questions hq
            JOIN questions q ON q.id = hq.question_id
            WHERE hq.homework_id = %s
            ORDER BY hq.position, hq.id
            """, (self.id,))
        return Question.from_rows(rows)

    def has_question(self, question_id):
        return self.db().fetch_one(
            "SELECT 1 AS found FROM homework_questions"
            " WHERE homework_id = %s AND question_id = %s",
            (self.id, question_id)) is not None

    def find_question(self, question_id):
        row = self.db().fetch_one(
            """
            SELECT q.*
            FROM homework_questions hq
            JOIN questions q ON q.id = hq.question_id
            WHERE hq.homework_id = %s AND hq.question_id = %s
            """, (self.id, question_id))
        return Question.from_row(row)

    def set_questions(self, question_ids):
        unique = []
        for question_id in question_ids:
            number = int(question_id)
            if number not in unique:
                unique.append(number)
        with self.db().transaction():
            self.db().execute("DELETE FROM homework_questions WHERE homework_id = %s",
                              (self.id,))
            for position, question_id in enumerate(unique, start=1):
                self.db().execute(
                    "INSERT INTO homework_questions (homework_id, question_id, position)"
                    " VALUES (%s, %s, %s)", (self.id, question_id, position))
        return unique

    def to_dict(self):
        return {
            "id": self.id,
            "teacher_id": self.teacher_id,
            "class_id": self.class_id,
            "title": self.title,
            "due_at": self.iso(self.due_at),
            "created_at": self.iso(self.created_at),
        }

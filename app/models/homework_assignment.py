<<<<<<< HEAD
"""HomeworkAssignment model: one row of homework_assignments (US-58/US-59).

Homework is a teacher-owned set of practice questions assigned to one class with a soft
due date. It never creates an exam session or timer.
"""
from app.models.base_model import BaseModel
=======
"""HomeworkAssignment model: one row of homework_assignments (US-31/US-32).

Homework is assigned to one class with a soft due date. It has no exam timer: students
attempt it at their own pace and late attempts are accepted and marked as late.
"""
from app.models.base_model import BaseModel
from app.models.homework_question import HomeworkQuestion
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36
from app.models.question import Question
from app.services import clock


class HomeworkAssignment(BaseModel):
    TABLE = "homework_assignments"
    COLUMNS = ("id", "teacher_id", "class_id", "title", "due_at", "created_at")
<<<<<<< HEAD
    EDITABLE = ("title", "class_id", "due_at")
    OWNER_COLUMN = "teacher_id"
    ADMIN_OWNS_ALL = False
    DEFAULT_ORDER = "id"
=======
    EDITABLE = ("title", "due_at", "class_id")
    OWNER_COLUMN = "teacher_id"
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36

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
<<<<<<< HEAD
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

=======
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
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36
    def question_ids(self):
        rows = self.db().fetch_all(
            "SELECT question_id FROM homework_questions WHERE homework_id = %s"
            " ORDER BY position, id", (self.id,))
        return [row["question_id"] for row in rows]

    def questions(self):
<<<<<<< HEAD
=======
        """The homework's questions in assigned order."""
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36
        rows = self.db().fetch_all(
            """
            SELECT q.*
            FROM homework_questions hq
            JOIN questions q ON q.id = hq.question_id
            WHERE hq.homework_id = %s
            ORDER BY hq.position, hq.id
            """, (self.id,))
        return Question.from_rows(rows)

<<<<<<< HEAD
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

=======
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

>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36
    def to_dict(self):
        return {
            "id": self.id,
            "teacher_id": self.teacher_id,
            "class_id": self.class_id,
            "title": self.title,
            "due_at": self.iso(self.due_at),
            "created_at": self.iso(self.created_at),
        }
<<<<<<< HEAD
=======


# A shorter import name used by some callers and templates.
Homework = HomeworkAssignment
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36

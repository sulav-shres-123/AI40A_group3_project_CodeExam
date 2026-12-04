"""Exam model: one row of the exams table (US-02 create exam)."""
from app.models.base_model import BaseModel
from app.models.question import Question
from app.models.test_case import TestCase

STATUSES = ("draft", "published", "closed", "archived")


def _iso(value):
    return value.isoformat() if value is not None else None


class Exam(BaseModel):
    STATUSES = STATUSES

    def __init__(self, id, title, teacher_id, duration_minutes, opens_at, closes_at,
                 language, status):
        self.id = id
        self.title = title
        self.teacher_id = teacher_id
        self.duration_minutes = duration_minutes
        self.opens_at = opens_at
        self.closes_at = closes_at
        self.language = language
        self.status = status

    @classmethod
    def from_row(cls, row):
        if row is None:
            return None
        return cls(row["id"], row["title"], row["teacher_id"], row["duration_minutes"],
                   row["opens_at"], row["closes_at"], row["language"], row["status"])

    @classmethod
    def find_by_id(cls, exam_id):
        return cls.from_row(cls.db().fetch_one("SELECT * FROM exams WHERE id = %s", (exam_id,)))

    @classmethod
    def create(cls, teacher_id, title, duration_minutes, language="python",
               opens_at=None, closes_at=None, status="draft"):
        """New exams always start as a draft (US-02)."""
        if status not in STATUSES:
            raise ValueError(f"Unknown exam status: {status}")
        db = cls.db()
        with db.transaction():
            new_id = db.execute(
                """
                INSERT INTO exams (title, teacher_id, duration_minutes, opens_at,
                                   closes_at, language, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (title, teacher_id, duration_minutes, opens_at, closes_at, language, status))
        return cls.find_by_id(new_id)

    @classmethod
    def list_published_for_student(cls, student_id):
        """Published exams assigned to any class the student is in (US-12), soonest first."""
        rows = cls.db().fetch_all(
            """
            SELECT DISTINCT e.*
            FROM exams e
            JOIN exam_classes ec ON ec.exam_id = e.id
            JOIN class_students cs ON cs.class_id = ec.class_id
            WHERE e.status = 'published' AND cs.student_id = %s
            ORDER BY e.opens_at IS NULL, e.opens_at, e.id
            """, (student_id,))
        return [cls.from_row(row) for row in rows]

    def question_summary(self):
        """(question_count, total_points) only: no statements or code, safe for students."""
        row = self.db().fetch_one(
            "SELECT COUNT(*) AS n, COALESCE(SUM(points), 0) AS total"
            " FROM questions WHERE exam_id = %s", (self.id,))
        return int(row["n"]), float(row["total"])

    def update(self, **fields):
        """Change an editable column; None clears a date window (US-03)."""
        allowed = ("title", "duration_minutes", "opens_at", "closes_at")
        changes, params = [], []
        for column in allowed:
            if column in fields:
                changes.append(f"{column} = %s")
                params.append(fields[column])
        if not changes:
            return self
        params.append(self.id)
        db = self.db()
        with db.transaction():
            db.execute(f"UPDATE exams SET {', '.join(changes)} WHERE id = %s", tuple(params))
        return self.find_by_id(self.id)

    @classmethod
    def delete(cls, exam_id):
        """Questions and their test cases go with the exam (ON DELETE CASCADE)."""
        db = cls.db()
        with db.transaction():
            db.execute("DELETE FROM exams WHERE id = %s", (exam_id,))

    def set_status(self, status):
        if status not in STATUSES:
            raise ValueError(f"Unknown exam status: {status}")
        db = self.db()
        with db.transaction():
            db.execute("UPDATE exams SET status = %s WHERE id = %s", (status, self.id))
        return self.find_by_id(self.id)

    def has_started(self):
        """True once any student has started this exam. After that, only archiving is allowed."""
        # US-18: also check submissions
        return self.db().fetch_one(
            "SELECT 1 AS found FROM exam_sessions WHERE exam_id = %s LIMIT 1",
            (self.id,)) is not None

    def class_ids(self):
        """Ids of the classes this exam is assigned to."""
        rows = self.db().fetch_all(
            "SELECT class_id FROM exam_classes WHERE exam_id = %s ORDER BY class_id", (self.id,))
        return [row["class_id"] for row in rows]

    def is_assigned_to_student(self, student_id):
        """True if the student is in at least one class assigned to this exam."""
        return self.db().fetch_one(
            """
            SELECT 1 AS found
            FROM exam_classes ec
            JOIN class_students cs ON cs.class_id = ec.class_id
            WHERE ec.exam_id = %s AND cs.student_id = %s
            LIMIT 1
            """, (self.id, student_id)) is not None

    def is_owned_by(self, user):
        """Teachers may only touch their own exams; admins may touch any."""
        return user is not None and (user.role == "admin" or self.teacher_id == user.id)

    def to_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "teacher_id": self.teacher_id,
            "duration_minutes": self.duration_minutes,
            "opens_at": _iso(self.opens_at),
            "closes_at": _iso(self.closes_at),
            "language": self.language,
            "status": self.status,
        }

    def publish_problems(self):
        """Human-readable reasons this exam cannot be published yet; empty when it can.

        Each rule is its own check, so US-08 can add the class and window rules
        without changing the shape of the result.
        """
        problems = []
        questions = Question.list_for_exam(self.id)
        if not questions:
            problems.append("The exam has no questions.")
        for question in questions:
            if TestCase.hidden_count(question.id) == 0:
                problems.append(f"Question {question.position} has no hidden test.")
        return problems
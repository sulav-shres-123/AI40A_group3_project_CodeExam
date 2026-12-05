"""Question model: one row of the questions table (US-04 add/edit/delete questions)."""
from app.models.base_model import BaseModel
from app.models.test_case import TestCase


def _iso(value):
    return value.isoformat() if value is not None else None


class Question(BaseModel):
    SOURCES = ("teacher", "student")

    def __init__(self, id, exam_id, position, title, statement, starter_code, points,
                 cpu_limit, memory_limit, author_id, source, approved_at):
        self.id = id
        self.exam_id = exam_id
        self.position = position
        self.title = title
        self.statement = statement
        self.starter_code = starter_code
        self.points = points
        self.cpu_limit = cpu_limit
        self.memory_limit = memory_limit
        self.author_id = author_id
        self.source = source
        self.approved_at = approved_at

    @classmethod
    def from_row(cls, row):
        if row is None:
            return None
        return cls(row["id"], row["exam_id"], row["position"], row["title"], row["statement"],
                   row["starter_code"], row["points"], row["cpu_limit"], row["memory_limit"],
                   row["author_id"], row["source"], row["approved_at"])

    @classmethod
    def find_by_id(cls, question_id):
        return cls.from_row(
            cls.db().fetch_one("SELECT * FROM questions WHERE id = %s", (question_id,)))

    @classmethod
    def list_for_exam(cls, exam_id):
        rows = cls.db().fetch_all(
            "SELECT * FROM questions WHERE exam_id = %s ORDER BY position, id", (exam_id,))
        return [cls.from_row(row) for row in rows]

    @classmethod
    def next_position(cls, exam_id):
        row = cls.db().fetch_one(
            "SELECT COALESCE(MAX(position), 0) AS last FROM questions WHERE exam_id = %s",
            (exam_id,))
        return int(row["last"]) + 1

    @classmethod
    def create(cls, exam_id, author_id, title, statement, starter_code="",
               points=10, cpu_limit=1.0, memory_limit=262144, position=None,
               source="teacher"):
        if source not in cls.SOURCES:
            raise ValueError(f"Unknown question source: {source}")
        db = cls.db()
        if position is None:
            position = cls.next_position(exam_id)
        with db.transaction():
            new_id = db.execute(
                """
                INSERT INTO questions (exam_id, position, title, statement, starter_code,
                                       points, cpu_limit, memory_limit, author_id, source,
                                       approved_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (exam_id, position, title, statement, starter_code, points, cpu_limit,
                 memory_limit, author_id, source, None))
        return cls.find_by_id(new_id)

    def update(self, **fields):
        allowed = ("position", "title", "statement", "starter_code", "points",
                   "cpu_limit", "memory_limit")
        changes, params = [], []
        for column in allowed:
            if column in fields and fields[column] is not None:
                changes.append(f"{column} = %s")
                params.append(fields[column])
        if not changes:
            return self
        params.append(self.id)
        db = self.db()
        with db.transaction():
            db.execute(f"UPDATE questions SET {', '.join(changes)} WHERE id = %s", tuple(params))
        return self.find_by_id(self.id)

    @classmethod
    def delete(cls, question_id):
        db = cls.db()
        with db.transaction():
            db.execute("DELETE FROM questions WHERE id = %s", (question_id,))

    def to_dict(self):
        return {
            "id": self.id,
            "exam_id": self.exam_id,
            "position": self.position,
            "title": self.title,
            "statement": self.statement,
            "starter_code": self.starter_code,
            "points": float(self.points),
            "cpu_limit": float(self.cpu_limit),
            "memory_limit": self.memory_limit,
            "author_id": self.author_id,
            "source": self.source,
            "approved_at": _iso(self.approved_at),
        }

    def to_student_dict(self):
        """The student view of a question. It must never include hidden tests."""
        return {
            "id": self.id,
            "title": self.title,
            "statement": self.statement,
            "starter_code": self.starter_code,
            "points": float(self.points),
            "cpu_limit": float(self.cpu_limit),
            "memory_limit": int(self.memory_limit),
            "sample_tests": [
                {"id": test.id, "stdin": test.stdin, "expected_output": test.expected_stdout}
                for test in TestCase.visible_for_question(self.id)
            ],
            "hidden_test_count": TestCase.hidden_count(self.id),
        }

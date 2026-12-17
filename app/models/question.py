"""Question model: one row of the questions table (US-04 add/edit/delete questions).

Finding, updating and deleting are inherited from BaseModel; update() changes only the
EDITABLE columns below.
"""
from app.models.base_model import BaseModel
from app.models.test_case import TestCase


class Question(BaseModel):
    TABLE = "questions"
    COLUMNS = ("id", "exam_id", "position", "title", "topic", "difficulty", "statement",
               "starter_code", "points", "cpu_limit", "memory_limit", "author_id", "source",
               "approved_at")
    EDITABLE = ("position", "title", "topic", "difficulty", "statement", "starter_code",
                "points", "cpu_limit", "memory_limit")  # update() is inherited and uses this
    SOURCES = ("teacher", "student")
    DIFFICULTIES = ("Easy", "Medium", "Hard")

    def __init__(self, id, exam_id, position, title, topic, difficulty, statement,
                 starter_code, points, cpu_limit, memory_limit, author_id, source, approved_at):
        self.id = id
        self.exam_id = exam_id
        self.position = position
        self.title = title
        self.topic = topic
        self.difficulty = difficulty
        self.statement = statement
        self.starter_code = starter_code
        self.points = points
        self.cpu_limit = cpu_limit
        self.memory_limit = memory_limit
        self.author_id = author_id
        self.source = source
        self.approved_at = approved_at

    # from_row, find_by_id, update, delete: inherited from BaseModel

    @classmethod
    def list_for_exam(cls, exam_id):
        return cls.find_all_where(order_by="position, id", exam_id=exam_id)

    @classmethod
    def next_position(cls, exam_id):
        return cls._next_position(exam_id=exam_id)

    @classmethod
    def list_practice(cls, topic=None, difficulty=None):
        """Practice-bank questions (exam_id IS NULL), optionally filtered."""
        conditions = ["exam_id IS NULL"]
        params = []
        if topic:
            conditions.append("topic = %s")
            params.append(topic)
        if difficulty:
            if difficulty not in cls.DIFFICULTIES:
                raise ValueError(f"Unknown question difficulty: {difficulty}")
            conditions.append("difficulty = %s")
            params.append(difficulty)
        rows = cls.db().fetch_all(
            "SELECT * FROM questions WHERE " + " AND ".join(conditions)
            + " ORDER BY topic, title, id", tuple(params))
        return cls.from_rows(rows)

    @classmethod
    def list_authored_practice(cls, teacher_id):
        """A teacher's own exam-less practice questions (US-30), newest first."""
        rows = cls.db().fetch_all(
            "SELECT * FROM questions WHERE exam_id IS NULL AND author_id = %s"
            " ORDER BY id DESC", (teacher_id,))
        return cls.from_rows(rows)

    @classmethod
    def practice_topics(cls):
        rows = cls.db().fetch_all(
            "SELECT DISTINCT topic FROM questions WHERE exam_id IS NULL ORDER BY topic")
        return [row["topic"] for row in rows]

    @classmethod
    def count_practice(cls):
        row = cls.db().fetch_one("SELECT COUNT(*) AS n FROM questions WHERE exam_id IS NULL")
        return int(row["n"])

    @classmethod
    def create(cls, exam_id, author_id, title, statement, starter_code="",
               points=10, cpu_limit=1.0, memory_limit=262144, position=None,
               source="teacher", topic="General", difficulty="Medium"):
        if source not in cls.SOURCES:
            raise ValueError(f"Unknown question source: {source}")
        if difficulty not in cls.DIFFICULTIES:
            raise ValueError(f"Unknown question difficulty: {difficulty}")
        if position is None:
            position = cls.next_position(exam_id)
        return cls.insert(exam_id=exam_id, position=position, title=title, topic=topic,
                          difficulty=difficulty, statement=statement, starter_code=starter_code,
                          points=points, cpu_limit=cpu_limit, memory_limit=memory_limit,
                          author_id=author_id, source=source, approved_at=None)

    def to_dict(self):
        return {
            "id": self.id,
            "exam_id": self.exam_id,
            "position": self.position,
            "title": self.title,
            "topic": self.topic,
            "difficulty": self.difficulty,
            "statement": self.statement,
            "starter_code": self.starter_code,
            "points": float(self.points),
            "cpu_limit": float(self.cpu_limit),
            "memory_limit": self.memory_limit,
            "author_id": self.author_id,
            "source": self.source,
            "approved_at": self.iso(self.approved_at),
        }

    def to_student_dict(self):
        """The student view of a question. It must never include hidden tests."""
        return {
            "id": self.id,
            "title": self.title,
            "topic": self.topic,
            "difficulty": self.difficulty,
            "statement": self.statement,
            "starter_code": self.starter_code,
            "points": float(self.points),
            "sample_tests": [
                {"id": test.id, "stdin": test.stdin, "expected_output": test.expected_stdout}
                for test in TestCase.visible_for_question(self.id)
            ],
            "hidden_test_count": TestCase.hidden_count(self.id),
        }

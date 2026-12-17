"""Question model: one row of the questions table (US-04 add/edit/delete questions).

Finding, updating and deleting are inherited from BaseModel; update() changes only the
EDITABLE columns below.
"""
from app.models.base_model import BaseModel
from app.models.test_case import TestCase


class Question(BaseModel):
    TABLE = "questions"
    COLUMNS = ("id", "exam_id", "position", "title", "statement", "starter_code", "points",
               "cpu_limit", "memory_limit", "author_id", "source", "approved_at")
    EDITABLE = ("position", "title", "statement", "starter_code", "points",
                "cpu_limit", "memory_limit")  # update() is inherited and uses this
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

    # from_row, find_by_id, update, delete: inherited from BaseModel

    @classmethod
    def list_for_exam(cls, exam_id):
        return cls.find_all_where(order_by="position, id", exam_id=exam_id)

    @classmethod
    def next_position(cls, exam_id):
        return cls._next_position(exam_id=exam_id)

    @classmethod
    def delete_and_renumber(cls, question_id, exam_id):
        """Delete a question, then number the exam's remaining questions 1, 2, 3...
        with no gaps (US-04). Both happen in one transaction."""
        with cls.db().transaction():
            cls.delete(question_id)
            for number, question in enumerate(cls.list_for_exam(exam_id), start=1):
                if question.position != number:
                    question.save(position=number)

    @classmethod
    def create(cls, exam_id, author_id, title, statement, starter_code="",
               points=10, cpu_limit=1.0, memory_limit=262144, position=None,
               source="teacher"):
        if source not in cls.SOURCES:
            raise ValueError(f"Unknown question source: {source}")
        if position is None:
            position = cls.next_position(exam_id)
        return cls.insert(exam_id=exam_id, position=position, title=title, statement=statement,
                          starter_code=starter_code, points=points, cpu_limit=cpu_limit,
                          memory_limit=memory_limit, author_id=author_id, source=source,
                          approved_at=None)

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
            "approved_at": self.iso(self.approved_at),
        }

    def to_student_dict(self):
        """The student view of a question. It must never include hidden tests."""
        return {
            "id": self.id,
            "title": self.title,
            "statement": self.statement,
            "starter_code": self.starter_code,
            "points": float(self.points),
            "sample_tests": [
                {"id": test.id, "stdin": test.stdin, "expected_output": test.expected_stdout}
                for test in TestCase.visible_for_question(self.id)
            ],
            "hidden_test_count": TestCase.hidden_count(self.id),
        }

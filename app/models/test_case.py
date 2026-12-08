"""Test-case model: one row of the test_cases table (US-05 sample tests).

Visible tests may be shown to students. Hidden tests must only ever be used for
grading, so student-facing code uses visible_for_question() and the worker uses
all_for_grading(). Never return all_for_grading() rows to a student.

Finding and deleting are inherited from BaseModel. update() is overridden to convert
is_hidden to 0/1, then calls the parent's update().
"""
from app.models.base_model import BaseModel


class TestCase(BaseModel):
    TABLE = "test_cases"
    COLUMNS = ("id", "question_id", "stdin", "expected_stdout", "is_hidden", "weight", "position")
    EDITABLE = ("stdin", "expected_stdout", "is_hidden", "weight", "position")

    def __init__(self, id, question_id, stdin, expected_stdout, is_hidden, weight, position):
        self.id = id
        self.question_id = question_id
        self.stdin = stdin
        self.expected_stdout = expected_stdout
        self.is_hidden = bool(is_hidden)
        self.weight = weight
        self.position = position

    # from_row, find_by_id, delete: inherited from BaseModel

    @classmethod
    def visible_for_question(cls, question_id):
        """The only test-case list a student may receive."""
        return cls.find_all_where(order_by="position, id", question_id=question_id, is_hidden=0)

    @classmethod
    def hidden_count(cls, question_id):
        return cls.count_where(question_id=question_id, is_hidden=1)

    @classmethod
    def all_for_question(cls, question_id):
        """Teacher authoring view; safe to show every test to its owner only."""
        return cls.find_all_where(order_by="position, id", question_id=question_id)

    # Name from the backend guide; same rows as all_for_question().
    all_for_grading = all_for_question

    @classmethod
    def next_position(cls, question_id):
        return cls._next_position(question_id=question_id)

    @classmethod
    def create(cls, question_id, stdin, expected_stdout, is_hidden=False,
               weight=1, position=None):
        if position is None:
            position = cls.next_position(question_id)
        return cls.insert(question_id=question_id, stdin=stdin, expected_stdout=expected_stdout,
                          is_hidden=int(bool(is_hidden)), weight=weight, position=position)

    def update(self, **fields):
        """Override: is_hidden is stored as 0/1, so convert it, then let the parent update."""
        if fields.get("is_hidden") is not None:
            fields["is_hidden"] = int(bool(fields["is_hidden"]))
        return super().update(**fields)

    def to_dict(self):
        return {
            "id": self.id,
            "question_id": self.question_id,
            "stdin": self.stdin,
            "expected_stdout": self.expected_stdout,
            "is_hidden": self.is_hidden,
            "weight": float(self.weight),
            "position": self.position,
        }

"""Test-case model: one row of the test_cases table (US-05 sample tests).

Visible tests may be shown to students. Hidden tests must only ever be used for
grading, so student-facing code uses visible_for_question() and the worker uses
all_for_grading(). Never return all_for_grading() rows to a student.
"""
from app.models.base_model import BaseModel


class TestCase(BaseModel):
    def __init__(self, id, question_id, stdin, expected_stdout, is_hidden, weight, position):
        self.id = id
        self.question_id = question_id
        self.stdin = stdin
        self.expected_stdout = expected_stdout
        self.is_hidden = bool(is_hidden)
        self.weight = weight
        self.position = position

    @classmethod
    def from_row(cls, row):
        if row is None:
            return None
        return cls(row["id"], row["question_id"], row["stdin"], row["expected_stdout"],
                   row["is_hidden"], row["weight"], row["position"])

    @classmethod
    def find_by_id(cls, test_id):
        return cls.from_row(cls.db().fetch_one("SELECT * FROM test_cases WHERE id = %s", (test_id,)))

    @classmethod
    def visible_for_question(cls, question_id):
        """The only test-case list a student may receive."""
        rows = cls.db().fetch_all(
            "SELECT * FROM test_cases WHERE question_id = %s AND is_hidden = 0 "
            "ORDER BY position, id", (question_id,))
        return [cls.from_row(row) for row in rows]

    @classmethod
    def hidden_count(cls, question_id):
        row = cls.db().fetch_one(
            "SELECT COUNT(*) AS n FROM test_cases WHERE question_id = %s AND is_hidden = 1",
            (question_id,))
        return int(row["n"])

    @classmethod
    def all_for_question(cls, question_id):
        """Teacher authoring view; safe to show every test to its owner only."""
        rows = cls.db().fetch_all(
            "SELECT * FROM test_cases WHERE question_id = %s ORDER BY position, id",
            (question_id,))
        return [cls.from_row(row) for row in rows]

    # Name from the backend guide; same rows as all_for_question().
    all_for_grading = all_for_question

    @classmethod
    def next_position(cls, question_id):
        row = cls.db().fetch_one(
            "SELECT COALESCE(MAX(position), 0) AS last FROM test_cases WHERE question_id = %s",
            (question_id,))
        return int(row["last"]) + 1

    @classmethod
    def create(cls, question_id, stdin, expected_stdout, is_hidden=False,
               weight=1, position=None):
        db = cls.db()
        if position is None:
            position = cls.next_position(question_id)
        with db.transaction():
            new_id = db.execute(
                """
                INSERT INTO test_cases (question_id, stdin, expected_stdout, is_hidden,
                                        weight, position)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (question_id, stdin, expected_stdout, int(bool(is_hidden)), weight, position))
        return cls.find_by_id(new_id)

    def update(self, stdin=None, expected_stdout=None, is_hidden=None, weight=None, position=None):
        changes, params = [], []
        for column, value in (("stdin", stdin), ("expected_stdout", expected_stdout),
                              ("is_hidden", None if is_hidden is None else int(bool(is_hidden))),
                              ("weight", weight), ("position", position)):
            if value is not None:
                changes.append(f"{column} = %s")
                params.append(value)
        if not changes:
            return self
        params.append(self.id)
        db = self.db()
        with db.transaction():
            db.execute(f"UPDATE test_cases SET {', '.join(changes)} WHERE id = %s", tuple(params))
        return self.find_by_id(self.id)

    @classmethod
    def delete(cls, test_id):
        db = cls.db()
        with db.transaction():
            db.execute("DELETE FROM test_cases WHERE id = %s", (test_id,))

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

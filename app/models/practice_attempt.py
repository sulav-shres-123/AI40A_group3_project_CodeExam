"""PracticeAttempt model: one row of practice_attempts (US-30).

Practice attempts are ungraded and belong only to the student who made them. They are
stored separately from exam submissions so practice can never affect a mark.
"""
from app.models.base_model import BaseModel
from app.services import clock

STATUSES = ("completed", "error")


class PracticeAttempt(BaseModel):
    TABLE = "practice_attempts"
    COLUMNS = ("id", "student_id", "question_id", "code", "status", "tests_passed",
               "tests_total", "attempted_at")
    OWNER_COLUMN = "student_id"
    ADMIN_OWNS_ALL = False
    STATUSES = STATUSES

    def __init__(self, id, student_id, question_id, code, status, tests_passed,
                 tests_total, attempted_at):
        self.id = id
        self.student_id = student_id
        self.question_id = question_id
        self.code = code
        self.status = status
        self.tests_passed = tests_passed
        self.tests_total = tests_total
        self.attempted_at = attempted_at

    @classmethod
    def create(cls, student_id, question_id, code, status, tests_passed, tests_total,
               attempted_at=None):
        """Insert one attempt; the time defaults to the server clock."""
        if status not in cls.STATUSES:
            raise ValueError(f"Unknown practice attempt status: {status}")
        if attempted_at is None:
            attempted_at = clock.now()
        return cls.insert(student_id=student_id, question_id=question_id, code=code,
                          status=status, tests_passed=tests_passed, tests_total=tests_total,
                          attempted_at=attempted_at)

    @classmethod
    def list_for_student(cls, student_id):
        rows = cls.db().fetch_all(
            "SELECT * FROM practice_attempts WHERE student_id = %s"
            " ORDER BY attempted_at DESC, id DESC", (student_id,))
        return cls.from_rows(rows)

    def to_dict(self):
        """Browser-safe history view: never sends the stored code back."""
        return {
            "id": self.id,
            "question_id": self.question_id,
            "status": self.status,
            "tests_passed": self.tests_passed,
            "tests_total": self.tests_total,
            "attempted_at": self.iso(self.attempted_at),
        }

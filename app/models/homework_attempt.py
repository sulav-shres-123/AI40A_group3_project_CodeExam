"""HomeworkAttempt model: one graded attempt on a homework question (US-59).

Kept separate from exam submissions and practice_attempts. Late attempts are accepted and
stored with is_late = 1, decided by the server clock when the attempt is made.
"""
from app.models.base_model import BaseModel
from app.services import clock

STATUSES = ("completed", "error")


class HomeworkAttempt(BaseModel):
    TABLE = "homework_attempts"
    COLUMNS = ("id", "homework_id", "student_id", "question_id", "code", "status",
               "tests_passed", "tests_total", "is_late", "attempted_at")
    OWNER_COLUMN = "student_id"
    ADMIN_OWNS_ALL = False
    STATUSES = STATUSES

    def __init__(self, id, homework_id, student_id, question_id, code, status,
                 tests_passed, tests_total, is_late, attempted_at):
        self.id = id
        self.homework_id = homework_id
        self.student_id = student_id
        self.question_id = question_id
        self.code = code
        self.status = status
        self.tests_passed = tests_passed
        self.tests_total = tests_total
        self.is_late = bool(is_late)
        self.attempted_at = attempted_at

    @classmethod
    def create(cls, homework_id, student_id, question_id, code, status, tests_passed,
               tests_total, is_late=False, attempted_at=None):
        if status not in cls.STATUSES:
            raise ValueError(f"Unknown homework attempt status: {status}")
        if attempted_at is None:
            attempted_at = clock.now()
        return cls.insert(homework_id=homework_id, student_id=student_id,
                          question_id=question_id, code=code, status=status,
                          tests_passed=tests_passed, tests_total=tests_total,
                          is_late=1 if is_late else 0, attempted_at=attempted_at)

    @classmethod
    def latest_for(cls, homework_id, student_id, question_id):
        return cls.from_row(cls.db().fetch_one(
            "SELECT * FROM homework_attempts"
            " WHERE homework_id = %s AND student_id = %s AND question_id = %s"
            " ORDER BY attempted_at DESC, id DESC LIMIT 1",
            (homework_id, student_id, question_id)))

    @classmethod
    def list_for_student_homework(cls, student_id, homework_id):
        rows = cls.db().fetch_all(
            "SELECT * FROM homework_attempts"
            " WHERE student_id = %s AND homework_id = %s"
            " ORDER BY attempted_at DESC, id DESC", (student_id, homework_id))
        return cls.from_rows(rows)

    def passed(self):
        return (self.status == "completed" and self.tests_total is not None
                and self.tests_total > 0 and self.tests_passed == self.tests_total)

    def to_dict(self):
        return {
            "id": self.id,
            "homework_id": self.homework_id,
            "question_id": self.question_id,
            "status": self.status,
            "tests_passed": self.tests_passed,
            "tests_total": self.tests_total,
            "is_late": self.is_late,
            "late": self.is_late,
            "attempted_at": self.iso(self.attempted_at),
        }

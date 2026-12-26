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
               "tests_total", "attempted_at", "homework_id", "is_late")
    OWNER_COLUMN = "student_id"
    ADMIN_OWNS_ALL = False
    STATUSES = STATUSES

    def __init__(self, id, student_id, question_id, code, status, tests_passed,
                 tests_total, attempted_at, homework_id=None, is_late=False):
        self.id = id
        self.student_id = student_id
        self.question_id = question_id
        self.code = code
        self.status = status
        self.tests_passed = tests_passed
        self.tests_total = tests_total
        self.attempted_at = attempted_at
        self.homework_id = homework_id
        self.is_late = bool(is_late)

    @classmethod
    def create(cls, student_id, question_id, code, status, tests_passed, tests_total,
               attempted_at=None, homework_id=None, is_late=False):
        """Insert one attempt; the time defaults to the server clock."""
        if status not in cls.STATUSES:
            raise ValueError(f"Unknown practice attempt status: {status}")
        if attempted_at is None:
            attempted_at = clock.now()
        return cls.insert(student_id=student_id, question_id=question_id, code=code,
                          status=status, tests_passed=tests_passed, tests_total=tests_total,
                          attempted_at=attempted_at, homework_id=homework_id,
                          is_late=1 if is_late else 0)

    @classmethod
    def list_for_student(cls, student_id):
        rows = cls.db().fetch_all(
            "SELECT * FROM practice_attempts WHERE student_id = %s"
            " ORDER BY attempted_at DESC, id DESC", (student_id,))
        return cls.from_rows(rows)

    @staticmethod
    def is_full_pass(status, tests_passed, tests_total):
        return (status == "completed" and tests_total is not None and tests_total > 0
                and tests_passed == tests_total)

    def passed(self):
        return self.is_full_pass(self.status, self.tests_passed, self.tests_total)

    @classmethod
    def solved_count_for_student(cls, student_id):
        """How many different questions the student has fully passed at least once."""
        row = cls.db().fetch_one(
            """
            SELECT COUNT(DISTINCT question_id) AS n
            FROM practice_attempts
            WHERE student_id = %s AND status = 'completed'
              AND tests_total > 0 AND tests_passed = tests_total
            """, (student_id,))
        return int(row["n"])

    @classmethod
    def completed_question_ids(cls, student_id, homework_id=None, practice_only=False):
        """Question ids the student has fully passed at least once.

        homework_id: only attempts made in that homework. practice_only: only practice
        attempts (the bank and practice sets), so homework never marks practice as done.
        """
        scope, params = "", (student_id,)
        if homework_id is not None:
            scope, params = " AND homework_id = %s", (student_id, homework_id)
        elif practice_only:
            scope = " AND homework_id IS NULL"
        rows = cls.db().fetch_all(
            """
            SELECT DISTINCT question_id
            FROM practice_attempts
            WHERE student_id = %s AND status = 'completed'
              AND tests_total > 0 AND tests_passed = tests_total""" + scope, params)
        return {row["question_id"] for row in rows}

    @classmethod
    def history_for_student(cls, student_id):
        """The student's attempts, newest first, with the question's bank details."""
        rows = cls.db().fetch_all(
            """
            SELECT pa.id, pa.question_id, pa.status, pa.tests_passed, pa.tests_total,
                   pa.attempted_at, pa.code, pa.homework_id, pa.is_late, q.title, q.topic, q.difficulty
            FROM practice_attempts pa
            JOIN questions q ON q.id = pa.question_id
            WHERE pa.student_id = %s
            ORDER BY pa.attempted_at DESC, pa.id DESC
            """, (student_id,))
        history = []
        for row in rows:
            item = {
                "id": row["id"],
                "question_id": row["question_id"],
                "question_title": row["title"],
                "topic": row["topic"],
                "difficulty": row["difficulty"],
                "status": row["status"],
                "tests_passed": row["tests_passed"],
                "tests_total": row["tests_total"],
                "passed": cls.is_full_pass(row["status"], row["tests_passed"],
                                           row["tests_total"]),
                "attempted_at": cls.iso(row["attempted_at"]),
                "code": row["code"],   # #49: the student's own code, shown in their history
            }
            # Only homework attempts carry the homework/late markers; ordinary practice
            # history keeps its existing shape for existing clients/tests.
            if row.get("homework_id") is not None:
                item["homework_id"] = row["homework_id"]
                item["is_late"] = bool(row["is_late"])
                item["late"] = bool(row["is_late"])
            history.append(item)
        return history

    @classmethod
    def latest_for_homework(cls, homework_id, student_id, question_id):
        """The student's newest attempt at one question in a homework assignment."""
        return cls.from_row(cls.db().fetch_one(
            "SELECT * FROM practice_attempts"
            " WHERE homework_id = %s AND student_id = %s AND question_id = %s"
            " ORDER BY attempted_at DESC, id DESC LIMIT 1",
            (homework_id, student_id, question_id)))

    @classmethod
    def list_for_homework(cls, homework_id, student_id):
        rows = cls.db().fetch_all(
            "SELECT * FROM practice_attempts"
            " WHERE homework_id = %s AND student_id = %s"
            " ORDER BY attempted_at DESC, id DESC", (homework_id, student_id))
        return cls.from_rows(rows)

    def to_dict(self):
        """Browser-safe history view: never sends the stored code back."""
        body = {
            "id": self.id,
            "question_id": self.question_id,
            "status": self.status,
            "tests_passed": self.tests_passed,
            "tests_total": self.tests_total,
            "attempted_at": self.iso(self.attempted_at),
        }
        if self.homework_id is not None:
            body["homework_id"] = self.homework_id
            body["is_late"] = bool(self.is_late)
            body["late"] = bool(self.is_late)
        return body

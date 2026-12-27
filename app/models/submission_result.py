"""SubmissionResult model: one row of submission_results (US-20 worker grading).

One row per test a submission ran against, including hidden tests. Only the worker writes here;
student-facing code may read just position, is_hidden and status.
"""
from app.models.base_model import BaseModel


class SubmissionResult(BaseModel):
    def __init__(self, id, submission_id, test_case_id, position, is_hidden, status, stdout,
                 stderr, time_ms, memory_kb, judge0_token):
        self.id = id
        self.submission_id = submission_id
        self.test_case_id = test_case_id
        self.position = position
        self.is_hidden = bool(is_hidden)
        self.status = status
        self.stdout = stdout
        self.stderr = stderr
        self.time_ms = time_ms
        self.memory_kb = memory_kb
        self.judge0_token = judge0_token

    @classmethod
    def from_row(cls, row):
        if row is None:
            return None
        return cls(row["id"], row["submission_id"], row["test_case_id"], row["position"],
                   row["is_hidden"], row["status"], row["stdout"], row["stderr"],
                   row["time_ms"], row["memory_kb"], row["judge0_token"])

    @classmethod
    def find_by_id(cls, result_id):
        return cls.from_row(cls.db().fetch_one(
            "SELECT * FROM submission_results WHERE id = %s", (result_id,)))

    @classmethod
    def for_submission(cls, submission_id):
        rows = cls.db().fetch_all(
            "SELECT * FROM submission_results WHERE submission_id = %s ORDER BY position, id",
            (submission_id,))
        return [cls.from_row(row) for row in rows]

    @classmethod
    def create(cls, submission_id, test_case, position, result):
        """Store one TestRunResult for `test_case` at `position` (1-based, in test order)."""
        db = cls.db()
        with db.transaction():
            new_id = db.execute(
                """
                INSERT INTO submission_results (submission_id, test_case_id, position, is_hidden,
                                                status, stdout, stderr, time_ms, memory_kb,
                                                judge0_token)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (submission_id, test_case.id, position, int(bool(test_case.is_hidden)),
                 result.status, result.stdout, result.stderr, result.time_ms, result.memory_kb,
                 result.judge0_token))
        return cls.find_by_id(new_id)

    def to_dict(self):
        """Worker view: every column. Students only ever receive position, is_hidden and
        status, built by the poll controller."""
        return {
            "id": self.id,
            "submission_id": self.submission_id,
            "test_case_id": self.test_case_id,
            "position": self.position,
            "is_hidden": self.is_hidden,
            "status": self.status,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "time_ms": self.time_ms,
            "memory_kb": self.memory_kb,
            "judge0_token": self.judge0_token,
        }

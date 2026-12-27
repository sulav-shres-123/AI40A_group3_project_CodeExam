"""US-20 (6/6): a restart or a Judge0 outage must never lose a submission or score it 0."""
from datetime import timedelta

from app.database import get_db
from app.models.exam import Exam
from app.models.question import Question
from app.models.submission import Submission
from app.models.test_case import TestCase as CaseRow
from app.services import clock, sandbox
from app.services.judge0_client import Judge0Unavailable
from tests.conftest import STUDENT, TEACHER
from worker.grading import TOO_MANY_ATTEMPTS, grade
from worker.queue import claim_one, reclaim_stale
from worker import run as worker_run
from worker.run import tick


def seed(app, user_id, count=1, tests=3):
    """A published exam, one question with `tests` cases and `count` queued submissions."""
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    with app.app_context():
        exam = Exam.create(teacher, "Recovery exam", 60, status="published")
        question = Question.create(exam.id, teacher, "Reverse", "Write it backwards.",
                                   points=10)
        for position in range(tests):
            CaseRow.create(question.id, f"in{position}", f"out{position}",
                           is_hidden=(position == 1))
        db = get_db()
        with db.transaction():
            session_id = db.execute(
                "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at)"
                " VALUES (%s, %s, %s, %s)",
                (exam.id, student, clock.now(), clock.now() + timedelta(minutes=60)))
            ids = [db.execute(
                "INSERT INTO submissions (session_id, question_id, code, submitted_at)"
                " VALUES (%s, %s, %s, %s)",
                (session_id, question.id, "print(1)", clock.now()))
                for _ in range(count)]
    return ids


def outage(code, tests):
    raise Judge0Unavailable("Judge0 is down")


def accepts_all(code, tests):
    return [sandbox.TestRunResult(test.id, sandbox.ACCEPTED, "", "", 5, 1000, None)
            for test in tests]


def test_outage_requeues_and_keeps_attempts(app, user_id, monkeypatch):
    submission_id = seed(app, user_id)[0]
    monkeypatch.setattr("worker.grading.run_tests", outage)

    with app.app_context():
        claim_one()
        after = grade(submission_id)

        assert after.status == "queued"
        assert after.claimed_at is None
        assert after.attempts == 1          # the try was counted, the row is not lost
        assert after.auto_score is None


def test_outage_at_the_limit_stops_retrying(app, user_id, monkeypatch):
    submission_id = seed(app, user_id)[0]
    app.config["WORKER_MAX_ATTEMPTS"] = 2
    monkeypatch.setattr("worker.grading.run_tests", outage)

    with app.app_context():
        claim_one()
        grade(submission_id)                 # first try: back to queued
        assert claim_one() == submission_id  # second try
        after = grade(submission_id)

        assert after.status == "error"
        assert after.error_message == TOO_MANY_ATTEMPTS
        assert after.auto_score is None
        assert after.attempts == 2
        assert claim_one() is None


def test_nothing_is_claimed_while_judge0_is_down(app, user_id, monkeypatch):
    ids = seed(app, user_id, count=3)
    monkeypatch.setattr(worker_run, "sandbox_is_up", lambda: False)
    monkeypatch.setattr("worker.grading.run_tests", outage)

    with app.app_context():
        for _ in range(20):                  # far more passes than WORKER_MAX_ATTEMPTS
            assert tick() is False           # False makes the worker sleep between passes
        rows = [Submission.find_by_id(i) for i in ids]
        assert [(row.status, row.attempts) for row in rows] == [("queued", 0)] * 3

        # Judge0 comes back: the same rows are graded with no one resubmitting.
        monkeypatch.setattr(worker_run, "sandbox_is_up", lambda: True)
        monkeypatch.setattr("worker.grading.run_tests", accepts_all)
        assert [tick() for _ in range(4)] == [True, True, True, False]
        rows = [Submission.find_by_id(i) for i in ids]
        assert [(row.status, row.attempts) for row in rows] == [("graded", 1)] * 3


def test_worker_pauses_after_putting_a_submission_back(app, user_id, monkeypatch):
    submission_id = seed(app, user_id)[0]
    monkeypatch.setattr(worker_run, "sandbox_is_up", lambda: True)   # answers, then fails
    monkeypatch.setattr("worker.grading.run_tests", outage)

    with app.app_context():
        assert tick() is False
        row = Submission.find_by_id(submission_id)
        assert (row.status, row.attempts) == ("queued", 1)


def test_empty_queue_does_not_call_judge0(app, monkeypatch):
    def unexpected():
        raise AssertionError("asked Judge0 with nothing to grade")
    monkeypatch.setattr(worker_run, "sandbox_is_up", unexpected)
    with app.app_context():
        assert tick() is False


def test_reclaim_stale_requeues_only_old_claims(app, user_id):
    old, fresh = seed(app, user_id, count=2)

    with app.app_context():
        db = get_db()
        assert claim_one() == old
        assert claim_one() == fresh
        with db.transaction():
            db.execute("UPDATE submissions SET claimed_at = %s WHERE id = %s",
                       (clock.now() - timedelta(minutes=11), old))

        reclaim_stale()

        old_row, fresh_row = Submission.find_by_id(old), Submission.find_by_id(fresh)
        assert (old_row.status, old_row.claimed_at) == ("queued", None)
        assert fresh_row.status == "running"


def test_burst_is_graded_exactly_once(app, user_id, monkeypatch):
    seed(app, user_id, count=20)
    monkeypatch.setattr(worker_run, "sandbox_is_up", lambda: True)
    monkeypatch.setattr("worker.grading.run_tests", accepts_all)

    with app.app_context():
        for _ in range(25):
            tick()

        rows = list(get_db().fetch_all(
            "SELECT status, attempts FROM submissions ORDER BY id"))
        results = get_db().fetch_one("SELECT COUNT(*) AS n FROM submission_results")["n"]

    assert [row["status"] for row in rows] == ["graded"] * 20
    assert [row["attempts"] for row in rows] == [1] * 20     # none claimed twice
    assert results == 60                                     # 3 rows each, no duplicates

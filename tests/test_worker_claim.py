"""US-20 (4/6): claiming queued rows. Two real MySQL connections compete here, no mocks."""
from datetime import datetime, timedelta

from app.database import Database, get_db
from app.models.exam import Exam
from app.models.question import Question
from app.services import clock
from tests.conftest import STUDENT, TEACHER
from worker.queue import claim_one


def seed_queued(app, user_id, count=1):
    """A published exam with one question and `count` queued submissions; returns their ids."""
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    with app.app_context():
        exam = Exam.create(teacher, "Worker exam", 60, status="published")
        question = Question.create(exam.id, teacher, "Reverse", "Write it backwards.")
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


def test_claim_one_marks_the_oldest_row_running(app, user_id, monkeypatch):
    first, second = seed_queued(app, user_id, count=2)
    claimed_at = datetime(2026, 12, 9, 10, 30)
    monkeypatch.setattr("app.services.clock.now", lambda: claimed_at)

    with app.app_context():
        db = get_db()
        assert claim_one(db) == first

        row = db.fetch_one("SELECT * FROM submissions WHERE id = %s", (first,))
        assert row["status"] == "running"
        assert row["attempts"] == 1
        assert row["claimed_at"] == claimed_at

        other = db.fetch_one("SELECT status, attempts FROM submissions WHERE id = %s", (second,))
        assert other == {"status": "queued", "attempts": 0}


def test_a_locked_row_is_never_claimed_twice(app, user_id):
    (only,) = seed_queued(app, user_id, count=1)

    with app.app_context():
        first_worker, second_worker = Database(), Database()
        try:
            with first_worker.transaction():
                assert claim_one(first_worker) == only
                # The row is locked and not committed yet: the other worker skips it.
                assert claim_one(second_worker) is None
            # Committed as running, so it is not in the queue for anybody any more.
            assert claim_one(second_worker) is None
        finally:
            first_worker.close()
            second_worker.close()


def test_a_second_worker_takes_the_next_row_without_waiting(app, user_id):
    first, second = seed_queued(app, user_id, count=2)

    with app.app_context():
        first_worker, second_worker = Database(), Database()
        try:
            with first_worker.transaction():
                assert claim_one(first_worker) == first
                # SKIP LOCKED: the locked row is skipped, the next one is taken immediately.
                assert claim_one(second_worker) == second
        finally:
            first_worker.close()
            second_worker.close()

    with app.app_context():
        rows = list(get_db().fetch_all(
            "SELECT id, status, attempts FROM submissions ORDER BY id"))
    assert rows == [
        {"id": first, "status": "running", "attempts": 1},
        {"id": second, "status": "running", "attempts": 1},
    ]


def test_graded_and_error_rows_are_never_claimed(app, user_id):
    graded, errored, queued = seed_queued(app, user_id, count=3)

    with app.app_context():
        db = get_db()
        with db.transaction():
            db.execute("UPDATE submissions SET status = 'graded' WHERE id = %s", (graded,))
            db.execute("UPDATE submissions SET status = 'error' WHERE id = %s", (errored,))
        assert claim_one(db) == queued

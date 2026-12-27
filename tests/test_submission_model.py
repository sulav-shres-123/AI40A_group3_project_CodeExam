"""US-20 (1/6): the submissions and submission_results tables and their models."""
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from app.database import get_db
from app.models.exam import Exam
from app.models.question import Question
from app.models.submission import Submission
from app.models.submission_result import SubmissionResult
from tests.conftest import STUDENT, TEACHER

STARTED = datetime(2026, 12, 8, 9, 0)
DEADLINE = STARTED + timedelta(minutes=60)


def run_sql(app, sql, params=()):
    with app.app_context():
        db = get_db()
        with db.transaction():
            return db.execute(sql, params)


@pytest.fixture
def world(app, user_id):
    """A published exam with one question and a session for STUDENT."""
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    with app.app_context():
        exam = Exam.create(teacher, "Midterm", 60, status="published")
        question = Question.create(exam.id, teacher, "Reverse", "S", points=10)
        exam_id, question_id = exam.id, question.id
    session_id = run_sql(
        app,
        "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at) "
        "VALUES (%s, %s, %s, %s)",
        (exam_id, student, STARTED, DEADLINE))
    return {"teacher": teacher, "student": student, "exam": exam_id,
            "question": question_id, "session": session_id}


def fake_result(status="Accepted"):
    return SimpleNamespace(status=status, stdout="out", stderr="", time_ms=5,
                           memory_kb=100, judge0_token="tok")


def test_create_queued_sets_the_queue_defaults(app, world):
    with app.app_context():
        row = Submission.create_queued(world["session"], world["question"], "print(1)")
        assert row.status == "queued"
        assert row.attempts == 0
        assert row.auto_submitted is False
        assert row.auto_score is None
        assert row.tests_passed is None
        assert row.tests_total is None
        assert row.submitted_at is not None
        assert row.code == "print(1)"


def test_find_open_for_finds_queued_and_running_but_not_graded(app, world):
    with app.app_context():
        row = Submission.create_queued(world["session"], world["question"], "x")
    assert row is not None
    run_sql(app, "UPDATE submissions SET status = 'running' WHERE id = %s", (row.id,))
    with app.app_context():
        assert Submission.find_open_for(world["session"], world["question"]).id == row.id
    run_sql(app, "UPDATE submissions SET status = 'graded' WHERE id = %s", (row.id,))
    with app.app_context():
        assert Submission.find_open_for(world["session"], world["question"]) is None


def test_find_latest_returns_the_newest_row(app, world):
    with app.app_context():
        first = Submission.create_queued(world["session"], world["question"], "first")
        second = Submission.create_queued(world["session"], world["question"], "second")
    assert first is not None and second is not None
    with app.app_context():
        latest = Submission.find_latest(world["session"], world["question"])
    assert latest.id == second.id
    assert latest.code == "second"


def test_to_student_dict_has_no_code_or_error(app, world):
    with app.app_context():
        row = Submission.create_queued(world["session"], world["question"], "secret code")
        body = row.to_student_dict()
    assert "code" not in body
    assert "error_message" not in body
    assert set(body) == {"id", "question_id", "status", "auto_submitted", "auto_score",
                         "tests_passed", "tests_total", "submitted_at"}
    assert body["auto_score"] is None


def test_results_come_back_in_position_order_and_keep_hidden(app, world):
    from app.models.test_case import TestCase

    with app.app_context():
        row = Submission.create_queued(world["session"], world["question"], "x")
        visible = TestCase.create(world["question"], "1 2", "3", is_hidden=False)
        hidden = TestCase.create(world["question"], "hidden-in", "hidden-out", is_hidden=True)
        SubmissionResult.create(row.id, visible, 2, fake_result())
        SubmissionResult.create(row.id, hidden, 1, fake_result())
        results = SubmissionResult.for_submission(row.id)
    assert [r.position for r in results] == [1, 2]
    assert [r.is_hidden for r in results] == [True, False]
    assert results[0].status == "Accepted"
    assert results[0].test_case_id == hidden.id

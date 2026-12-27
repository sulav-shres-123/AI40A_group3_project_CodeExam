"""US-22 (8/8): partial credit and failure statuses through the real API and worker.

The sandbox is faked by monkeypatching worker.grading.run_tests; Flask and the worker code
under test are the real ones. Hidden test data must never appear in any response.
"""
from datetime import datetime, timedelta

import pytest

from app.database import get_db
from app.models.exam import Exam
from app.models.question import Question
from app.models.test_case import TestCase as CaseRow
from app.services import sandbox
from app.services.judge0_client import Judge0Unavailable
from app.services.sandbox import Limits
from tests.conftest import STUDENT, TEACHER
from worker.grading import grade
from worker.queue import claim_one

NOW = datetime(2026, 12, 8, 9, 5)
HIDDEN_STDIN = "hidden-stdin-8k3q"
HIDDEN_EXPECTED = "hidden-output-4m7z"
HIDDEN_POSITIONS = (2, 4)


def assert_no_hidden(response):
    text = response.get_data(as_text=True)
    assert HIDDEN_STDIN not in text
    assert HIDDEN_EXPECTED not in text


@pytest.fixture
def world(app, user_id, monkeypatch):
    """A published exam with one 10-point question and 5 tests (2 hidden), plus an active
    session for STUDENT whose deadline is still in the future."""
    monkeypatch.setattr("app.services.clock.now", lambda: NOW)
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    with app.app_context():
        exam = Exam.create(teacher, "Partial credit", 60, status="published")
        question = Question.create(exam.id, teacher, "Reverse", "Write it backwards.",
                                   points=10)
        for position in range(1, 6):
            hidden = position in HIDDEN_POSITIONS
            CaseRow.create(question.id,
                           HIDDEN_STDIN if hidden else f"in{position}",
                           HIDDEN_EXPECTED if hidden else f"out{position}",
                           is_hidden=hidden)
        db = get_db()
        with db.transaction():
            session_id = db.execute(
                "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at)"
                " VALUES (%s, %s, %s, %s)",
                (exam.id, student, NOW - timedelta(minutes=5),
                 NOW + timedelta(minutes=55)))
        ids = {"exam": exam.id, "question": question.id, "session": session_id,
               "student": student}
    return ids


def submit(client, world):
    return client.post("/api/submissions", json={
        "session_id": world["session"],
        "question_id": world["question"],
        "code": "print(1)",
    })


def queue(client, world):
    response = submit(client, world)
    assert response.status_code == 202
    assert_no_hidden(response)
    body = response.get_json()
    assert body["status"] == "queued"
    return body["submission_id"]


def fake_run(statuses):
    """Stand-in for sandbox.run_tests giving one status per test, in order."""
    def run(code, tests):
        return [sandbox.TestRunResult(test.id, status, "", "", 5, 1000, None)
                for test, status in zip(tests, statuses)]
    return run


def test_three_of_five_on_a_ten_point_question_is_six(app, client, login, world, monkeypatch):
    login(STUDENT)
    submission_id = queue(client, world)
    monkeypatch.setattr("worker.grading.run_tests", fake_run([
        sandbox.ACCEPTED, sandbox.ACCEPTED, sandbox.WRONG_ANSWER,
        sandbox.ACCEPTED, sandbox.TIME_LIMIT]))

    with app.app_context():
        assert claim_one() == submission_id
        graded = grade(submission_id)
        assert graded.status == "graded"

    poll = client.get(f"/api/submissions/{submission_id}")
    assert poll.status_code == 200
    assert_no_hidden(poll)
    body = poll.get_json()
    assert body["status"] == "graded"
    assert body["auto_score"] == 6.0
    assert (body["tests_passed"], body["tests_total"]) == (3, 5)
    assert body["max_points"] == 10.0
    assert [(r["position"], r["is_hidden"], r["status"]) for r in body["results"]] == [
        (1, False, sandbox.ACCEPTED),
        (2, True, sandbox.ACCEPTED),
        (3, False, sandbox.WRONG_ANSWER),
        (4, True, sandbox.ACCEPTED),
        (5, False, sandbox.TIME_LIMIT),
    ]


def test_trailing_spaces_are_not_a_wrong_answer():
    assert sandbox.outputs_match("42   \n\n", "42")
    raw_result = {
        "token": "t", "status_id": 3, "stdout": "42   \n\n", "stderr": "",
        "compile_output": "", "message": "", "time": 0.01, "memory": 1000, "exit_code": 0,
    }
    status = sandbox.map_status(raw_result, "42", Limits().memory_kb)
    assert status == sandbox.ACCEPTED


def test_internal_error_is_retried_and_never_scored_zero(app, client, login, world,
                                                         monkeypatch):
    login(STUDENT)
    submission_id = queue(client, world)
    monkeypatch.setattr("worker.grading.run_tests", fake_run([
        sandbox.ACCEPTED, sandbox.INTERNAL_ERROR, sandbox.ACCEPTED,
        sandbox.ACCEPTED, sandbox.ACCEPTED]))

    with app.app_context():
        assert claim_one() == submission_id
        after = grade(submission_id)
        assert after.status == "queued"
        assert after.auto_score is None

    retry_poll = client.get(f"/api/submissions/{submission_id}")
    assert_no_hidden(retry_poll)
    body = retry_poll.get_json()
    assert body["status"] == "queued"
    assert body["auto_score"] is None
    assert body["results"] == []

    monkeypatch.setattr("worker.grading.run_tests", fake_run([sandbox.ACCEPTED] * 5))
    with app.app_context():
        assert claim_one() == submission_id
        graded = grade(submission_id)
        assert graded.status == "graded"
        assert float(graded.auto_score) == 10.0

    final = client.get(f"/api/submissions/{submission_id}")
    assert_no_hidden(final)
    final_body = final.get_json()
    assert final_body["status"] == "graded"
    assert final_body["auto_score"] == 10.0
    assert (final_body["tests_passed"], final_body["tests_total"]) == (5, 5)


def test_judge0_down_keeps_the_submission_queued(app, client, login, world, monkeypatch):
    login(STUDENT)
    submission_id = queue(client, world)

    def outage(code, tests):
        raise Judge0Unavailable("Judge0 is down")

    monkeypatch.setattr("worker.grading.run_tests", outage)
    with app.app_context():
        assert claim_one() == submission_id
        after = grade(submission_id)
        assert after.status == "queued"
        assert after.attempts == 1
        assert after.auto_score is None

    poll = client.get(f"/api/submissions/{submission_id}")
    assert_no_hidden(poll)
    body = poll.get_json()
    assert body["status"] == "queued"
    assert body["auto_score"] is None
    assert body["tests_passed"] is None
    assert body["results"] == []

    monkeypatch.setattr("worker.grading.run_tests", fake_run([sandbox.ACCEPTED] * 5))
    with app.app_context():
        assert claim_one() == submission_id
        graded = grade(submission_id)
        assert graded.status == "graded"
        assert graded.attempts == 2
        assert float(graded.auto_score) == 10.0

"""US-19 (4/4): a closed tab is auto-submitted and graded, proven end to end."""
from datetime import datetime, timedelta

import pytest

from app.database import get_db
from app.models.exam import Exam
from app.models.exam_session import ExamSession
from app.models.question import Question
from app.models.test_case import TestCase as CaseRow
from app.services import sandbox
from tests.conftest import STUDENT, TEACHER
from worker.grading import grade
from worker.queue import claim_one
from worker.sweep import finalise_expired

STARTED = datetime(2026, 12, 11, 9, 0)
DEADLINE = STARTED + timedelta(minutes=60)
BEFORE = STARTED + timedelta(minutes=5)
AFTER = DEADLINE + timedelta(seconds=1)

HIDDEN_STDIN = "hidden-input-e2e"
HIDDEN_EXPECTED = "hidden-output-e2e"


@pytest.fixture
def world(app, user_id):
    """A published exam, a session and one question with one visible and one hidden test."""
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    with app.app_context():
        exam = Exam.create(teacher, "Closed tab exam", 60, status="published")
        question = Question.create(exam.id, teacher, "Reverse", "Write it backwards.",
                                   points=10)
        CaseRow.create(question.id, "1 2", "3")
        CaseRow.create(question.id, HIDDEN_STDIN, HIDDEN_EXPECTED, is_hidden=True)
        db = get_db()
        with db.transaction():
            session_id = db.execute(
                "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at)"
                " VALUES (%s, %s, %s, %s)", (exam.id, student, STARTED, DEADLINE))
    return {"session": session_id, "question": question.id, "student": student}


def test_a_closed_tab_is_auto_submitted_and_graded(app, client, login, world, monkeypatch):
    holder = {"now": BEFORE}
    monkeypatch.setattr("app.services.clock.now", lambda: holder["now"])
    login(STUDENT)
    code_url = (f"/api/sessions/{world['session']}/questions/{world['question']}/code")

    # The student saves their code, then closes the tab: no further requests.
    assert client.put(code_url, json={"code": "print(last)"}).status_code == 201

    # Time runs out while nobody is looking.
    holder["now"] = AFTER
    monkeypatch.setattr("worker.grading.run_tests",
                        lambda code, tests: [
                            sandbox.TestRunResult(t.id, sandbox.ACCEPTED, "", "", 5, 1000, None)
                            for t in tests])

    with app.app_context():
        assert finalise_expired() == 1
        submission_id = claim_one()
        graded = grade(submission_id)

        assert graded.status == "graded"
        assert graded.auto_submitted is True
        assert float(graded.auto_score) == 10.0
        assert (graded.tests_passed, graded.tests_total) == (2, 2)
        assert len(list(get_db().fetch_all("SELECT id FROM submissions"))) == 1
        assert ExamSession.find_by_id(world["session"]).status == "submitted"

    # The student can read the result, and it carries no hidden test data.
    response = client.get(f"/api/submissions/{submission_id}")
    assert response.status_code == 200
    body = response.get_json()
    assert body["status"] == "graded"
    assert len(body["results"]) == 2
    text = response.get_data(as_text=True)
    assert HIDDEN_STDIN not in text
    assert HIDDEN_EXPECTED not in text

    # Once time is up, nothing new is accepted.
    assert client.post("/api/submissions", json={
        "session_id": world["session"], "question_id": world["question"],
        "code": "late"}).status_code == 409
    assert client.put(code_url, json={"code": "late"}).status_code == 409

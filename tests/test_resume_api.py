"""US-17 (4/7): GET /api/sessions/<id>/resume gives the workspace everything it needs to
reopen an interrupted session: the unchanged clock and every question with its saved code.

Hidden tests never appear here; only the visible sample tests do.
"""
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from app.database import get_db
from app.models.exam import Exam
from app.models.question import Question
from app.models.school_class import SchoolClass
from app.models.test_case import TestCase as CaseRow
from tests.conftest import ADMIN, STUDENT, TEACHER

OPENS = datetime(2026, 12, 10, 9, 0)
CLOSES = datetime(2026, 12, 10, 12, 0)
STARTED = OPENS + timedelta(minutes=10)
DEADLINE = STARTED + timedelta(minutes=60)
NOW = STARTED + timedelta(minutes=5)
HIDDEN_STDIN = "hidden-resume-stdin-7k2"
HIDDEN_EXPECTED = "hidden-resume-output-9q4"


def set_now(monkeypatch, moment):
    monkeypatch.setattr("app.services.clock.now", lambda: moment)


def run_sql(app, sql, params=()):
    with app.app_context():
        db = get_db()
        with db.transaction():
            return db.execute(sql, params)


def assert_hidden_absent(response):
    text = response.get_data(as_text=True)
    assert HIDDEN_STDIN not in text
    assert HIDDEN_EXPECTED not in text


@pytest.fixture
def world(app, user_id, make_user):
    """A published exam assigned to class A (STUDENT is in it) with three questions and one
    hidden test on Q1, plus an active session for STUDENT."""
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    other_student = make_user("student")
    with app.app_context():
        exam = Exam.create(teacher, "Midterm", 60, opens_at=OPENS, closes_at=CLOSES,
                           status="published")
        q1 = Question.create(exam.id, teacher, "Reverse", "Reverse it.", points=10)
        q2 = Question.create(exam.id, teacher, "Sum", "Add two numbers.", points=15)
        q3 = Question.create(exam.id, teacher, "Untouched", "Never opened.", points=20)
        CaseRow.create(q1.id, "visible-in", "visible-out", is_hidden=False)
        CaseRow.create(q1.id, HIDDEN_STDIN, HIDDEN_EXPECTED, is_hidden=True)
        CaseRow.create(q2.id, HIDDEN_STDIN, HIDDEN_EXPECTED, is_hidden=True)
        class_a = SchoolClass.create("CS200", "A", teacher)
        class_a.add_student(student)
        class_a.add_student(other_student)
        db = get_db()
        with db.transaction():
            db.execute("INSERT INTO exam_classes (exam_id, class_id) VALUES (%s, %s)",
                       (exam.id, class_a.id))
            session_id = db.execute(
                "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at)"
                " VALUES (%s, %s, %s, %s)",
                (exam.id, student, STARTED, DEADLINE))
    return {"exam": exam.id, "teacher": teacher, "student": student,
            "other_student": other_student, "session": session_id,
            "questions": [q1.id, q2.id, q3.id]}


def resumed_questions(client, world):
    response = client.get(f"/api/sessions/{world['session']}/resume")
    assert response.status_code == 200
    return response, response.get_json()


def test_resume_returns_every_question_with_its_latest_code(app, client, login, world,
                                                            monkeypatch):
    login(STUDENT)

    set_now(monkeypatch, NOW - timedelta(minutes=2))
    q2 = world["questions"][1]
    first = client.put(f"/api/sessions/{world['session']}/questions/{q2}/code",
                       json={"code": "draft one"})
    assert first.status_code == 201

    set_now(monkeypatch, NOW)
    second = client.put(f"/api/sessions/{world['session']}/questions/{q2}/code",
                        json={"code": "draft two"})
    assert second.status_code == 201
    answered = client.post(f"/api/sessions/{world['session']}/answers",
                           json={"question_id": world["questions"][0], "code": "final q1"})
    assert answered.status_code == 200

    response, body = resumed_questions(client, world)
    assert_hidden_absent(response)

    assert body["session_id"] == world["session"]
    assert body["status"] == "active"
    assert body["exam_title"] == "Midterm"
    assert body["started_at"] == STARTED.isoformat()
    assert body["deadline_at"] == DEADLINE.isoformat()
    assert body["server_now"] == NOW.isoformat()
    assert body["seconds_left"] == int((DEADLINE - NOW).total_seconds())

    questions = body["questions"]
    assert [question["number"] for question in questions] == [1, 2, 3]
    assert [question["id"] for question in questions] == world["questions"]
    assert [question["title"] for question in questions] == ["Reverse", "Sum", "Untouched"]
    assert [question["points"] for question in questions] == [10.0, 15.0, 20.0]
    assert [question["status"] for question in questions] == [
        "submitted", "in_progress", "not_started"]

    q1, q2, q3 = questions
    assert q1["saved_code"] == "final q1"
    assert q1["saved_at"] == NOW.isoformat()
    assert q1["submission"]["status"] == "queued"

    assert q2["saved_code"] == "draft two"
    assert q2["saved_at"] == NOW.isoformat()
    assert q2["submission"] is None

    assert q3["saved_code"] is None
    assert q3["saved_at"] is None
    assert q3["submission"] is None


def test_resume_returns_only_the_visible_sample_tests(app, client, login, world,
                                                       monkeypatch):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    response, body = resumed_questions(client, world)
    assert_hidden_absent(response)

    q1, q2, _ = body["questions"]
    assert [(test["stdin"], test["expected_output"]) for test in q1["sample_tests"]] == [
        ("visible-in", "visible-out")]
    assert q2["sample_tests"] == []
    assert q1["hidden_test_count"] == 1
    assert q2["hidden_test_count"] == 1


def test_resume_does_not_touch_the_session(app, client, login, world, monkeypatch):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    resumed_questions(client, world)
    with app.app_context():
        row = get_db().fetch_one(
            "SELECT started_at, deadline_at, status FROM exam_sessions WHERE id = %s",
            (world["session"],))
    assert row["started_at"] == STARTED
    assert row["deadline_at"] == DEADLINE
    assert row["status"] == "active"


def test_resume_refuses_another_students_session(app, client, world, monkeypatch):
    set_now(monkeypatch, NOW)
    with app.app_context():
        email = get_db().fetch_one("SELECT email FROM users WHERE id = %s",
                                   (world["other_student"],))["email"]
    client.post("/login", data={"email": email, "password": "extra-pass-1"})
    response = client.get(f"/api/sessions/{world['session']}/resume")
    assert response.status_code == 403


def test_resume_of_a_missing_session_is_404(client, login, world, monkeypatch):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    assert client.get("/api/sessions/99999/resume").status_code == 404


def test_resume_at_the_deadline_is_409(app, client, login, world, monkeypatch):
    set_now(monkeypatch, DEADLINE)
    login(STUDENT)
    response = client.get(f"/api/sessions/{world['session']}/resume")
    assert response.status_code == 409
    assert response.get_json()["message"] == "Time is up."


def test_resume_after_submission_is_409(app, client, login, world, monkeypatch):
    set_now(monkeypatch, NOW)
    run_sql(app, "UPDATE exam_sessions SET status = 'submitted' WHERE id = %s",
            (world["session"],))
    login(STUDENT)
    response = client.get(f"/api/sessions/{world['session']}/resume")
    assert response.status_code == 409


@pytest.mark.parametrize("person", [TEACHER, ADMIN])
def test_teachers_and_admins_cannot_resume(client, login, world, person, monkeypatch):
    set_now(monkeypatch, NOW)
    login(person)
    assert client.get(f"/api/sessions/{world['session']}/resume").status_code == 403


def test_a_visitor_is_401(client, world, monkeypatch):
    set_now(monkeypatch, NOW)
    assert client.get(f"/api/sessions/{world['session']}/resume").status_code == 401


# ---------- workspace page (US-17 6/7): restored code + resumed notice ----------

JS_FILE = Path(__file__).resolve().parent.parent / "app" / "static" / "js" / "exam_workspace.js"


def test_workspace_page_for_an_active_session_shows_the_resumed_notice(
        app, client, login, world, monkeypatch):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    response = client.get(f"/student/sessions/{world['session']}/workspace")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'id="resumeNotice"' in html
    assert "Session resumed" in html
    assert 'data-resumed="1"' in html


def test_exam_workspace_needs_full_screen_and_submits_only_as_a_whole(
        app, client, login, world, monkeypatch):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    html = client.get(f"/student/sessions/{world['session']}/workspace").get_data(as_text=True)
    # US-25: a cover with one action until the student is in full screen
    assert 'id="fsGate"' in html
    assert 'id="fsGateEnter"' in html
    assert "Continue without it" not in html
    # US-18: no per-question submit in an exam; Submit exam sends every answer
    assert 'id="submitSolution"' not in html
    assert 'id="submitExam"' in html
    # the side panes can be dragged wider or narrower
    assert html.count('data-pane-resize=') == 2


def test_placeholder_workspace_has_no_resumed_notice(client, login):
    login(STUDENT)
    response = client.get("/student/exam-workspace")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Session resumed" not in html
    assert "resumeNotice" not in html
    assert "data-resumed" not in html


def test_workspace_js_loads_the_whole_session_from_resume():
    source = JS_FILE.read_text(encoding="utf-8")
    assert '"/resume"' in source
    assert '"/questions"' not in source
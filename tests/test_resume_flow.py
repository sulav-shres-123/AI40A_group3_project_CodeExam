"""US-17 (7/7): the acceptance flow. A browser restart restores every question's latest code,
logs the reconnect, and adds no time to the exam session."""
from datetime import datetime, timedelta

import pytest

from app.database import get_db
from app.models.exam import Exam
from app.models.question import Question
from app.models.school_class import SchoolClass
from app.models.test_case import TestCase as CaseRow
from tests.conftest import STUDENT, TEACHER

OPENS = datetime(2026, 12, 10, 9, 0)
CLOSES = datetime(2026, 12, 10, 12, 0)
START_AT = OPENS + timedelta(minutes=10)
HIDDEN_STDIN = "hidden-flow-stdin-4m8"
HIDDEN_EXPECTED = "hidden-flow-output-6p1"


def set_now(monkeypatch, moment):
    monkeypatch.setattr("app.services.clock.now", lambda: moment)


def login_again(client, monkeypatch):
    """Simulate a browser restart: the old cookie is gone and the student signs in fresh."""
    with client.session_transaction() as session:
        session.clear()
    client.post("/login", data={"email": STUDENT["email"], "password": STUDENT["password"]})


@pytest.fixture
def world(app, user_id):
    """A published 60-minute exam with three questions, assigned to class A with STUDENT."""
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    with app.app_context():
        exam = Exam.create(teacher, "Midterm", 60, opens_at=OPENS, closes_at=CLOSES,
                           status="published")
        q1 = Question.create(exam.id, teacher, "Reverse", "R", points=10)
        q2 = Question.create(exam.id, teacher, "Sum", "S", points=15)
        q3 = Question.create(exam.id, teacher, "Untouched", "U", points=20)
        CaseRow.create(q1.id, "visible-in", "visible-out", is_hidden=False)
        CaseRow.create(q1.id, HIDDEN_STDIN, HIDDEN_EXPECTED, is_hidden=True)
        CaseRow.create(q2.id, HIDDEN_STDIN, HIDDEN_EXPECTED, is_hidden=True)
        class_a = SchoolClass.create("CS200", "A", teacher)
        class_a.add_student(student)
        db = get_db()
        with db.transaction():
            db.execute("INSERT INTO exam_classes (exam_id, class_id) VALUES (%s, %s)",
                       (exam.id, class_a.id))
    return {"exam": exam.id, "student": student, "questions": [q1.id, q2.id, q3.id]}


def test_browser_restart_restores_code_and_adds_no_time(app, client, login, world, monkeypatch):
    set_now(monkeypatch, START_AT)
    login(STUDENT)

    started = client.post(f"/api/exams/{world['exam']}/start")
    assert started.status_code == 201
    first = started.get_json()
    session_id = first["session_id"]
    assert first["seconds_left"] == 60 * 60

    q1, q2, _ = world["questions"]
    set_now(monkeypatch, START_AT + timedelta(minutes=1))
    assert client.put(f"/api/sessions/{session_id}/questions/{q2}/code",
                      json={"code": "draft one"}).status_code == 201
    set_now(monkeypatch, START_AT + timedelta(minutes=2))
    assert client.put(f"/api/sessions/{session_id}/questions/{q2}/code",
                      json={"code": "draft two"}).status_code == 201
    assert client.post(f"/api/sessions/{session_id}/answers",
                       json={"question_id": q1, "code": "final q1"}).status_code == 200

    set_now(monkeypatch, START_AT + timedelta(minutes=10))
    login_again(client, monkeypatch)

    reopened = client.post(f"/api/exams/{world['exam']}/start")
    assert reopened.status_code == 200
    second = reopened.get_json()
    assert second["session_id"] == session_id
    assert second["started_at"] == first["started_at"]
    assert second["deadline_at"] == first["deadline_at"]
    assert second["seconds_left"] == first["seconds_left"] - 600

    resumed = client.get(f"/api/sessions/{session_id}/resume")
    assert resumed.status_code == 200
    body = resumed.get_json()
    assert body["seconds_left"] == first["seconds_left"] - 600
    assert body["started_at"] == first["started_at"]
    assert body["deadline_at"] == first["deadline_at"]

    questions = body["questions"]
    assert [question["status"] for question in questions] == [
        "submitted", "in_progress", "not_started"]
    assert questions[0]["saved_code"] == "final q1"
    assert questions[1]["saved_code"] == "draft two"
    assert questions[2]["saved_code"] is None

    with app.app_context():
        count = get_db().fetch_one(
            "SELECT COUNT(*) AS n FROM exam_sessions WHERE exam_id = %s AND student_id = %s",
            (world["exam"], world["student"]))["n"]
    assert count == 1


def test_reconnect_is_logged_with_the_server_clock(app, client, login, world, monkeypatch):
    set_now(monkeypatch, START_AT)
    login(STUDENT)
    session_id = client.post(f"/api/exams/{world['exam']}/start").get_json()["session_id"]

    reconnected_at = START_AT + timedelta(minutes=7)
    set_now(monkeypatch, reconnected_at)
    login_again(client, monkeypatch)

    response = client.post(f"/api/sessions/{session_id}/events",
                           json={"event_type": "reconnect", "detail": "browser reopened"})
    assert response.status_code == 201
    event = response.get_json()
    assert event["event_type"] == "reconnect"
    assert event["occurred_at"] == reconnected_at.isoformat()

    with app.app_context():
        rows = get_db().fetch_all(
            "SELECT event_type, occurred_at FROM integrity_events WHERE session_id = %s"
            " ORDER BY id", (session_id,))
    assert len(rows) == 1
    assert rows[0]["event_type"] == "reconnect"
    assert rows[0]["occurred_at"] == reconnected_at


def test_resumed_workspace_and_responses_never_leak_hidden_tests(app, client, login, world,
                                                                 monkeypatch):
    set_now(monkeypatch, START_AT)
    login(STUDENT)
    session_id = client.post(f"/api/exams/{world['exam']}/start").get_json()["session_id"]

    set_now(monkeypatch, START_AT + timedelta(minutes=10))
    login_again(client, monkeypatch)

    page = client.get(f"/student/sessions/{session_id}/workspace")
    assert page.status_code == 200
    assert "Session resumed" in page.get_data(as_text=True)

    resumed = client.get(f"/api/sessions/{session_id}/resume")
    assert resumed.status_code == 200
    events = client.post(f"/api/sessions/{session_id}/events",
                         json={"event_type": "reconnect"})
    assert events.status_code == 201

    for response in (page, resumed, events):
        text = response.get_data(as_text=True)
        assert HIDDEN_STDIN not in text
        assert HIDDEN_EXPECTED not in text

"""US-17 (2/7): POST /api/sessions/<id>/events records workspace integrity signals."""
from datetime import datetime, timedelta

import pytest

from app.database import get_db
from app.models.exam import Exam
from app.models.integrity_event import IntegrityEvent
from app.models.question import Question
from app.models.test_case import TestCase as CaseRow
from tests.conftest import ADMIN, STUDENT, TEACHER

STARTED = datetime(2026, 12, 10, 9, 0)
DEADLINE = STARTED + timedelta(minutes=60)
NOW = STARTED + timedelta(minutes=5)
HIDDEN_STDIN = "hidden-integrity-in-93x"
HIDDEN_EXPECTED = "hidden-integrity-out-27q"


def set_now(monkeypatch, moment):
    monkeypatch.setattr("app.services.clock.now", lambda: moment)


def run_sql(app, sql, params=()):
    with app.app_context():
        db = get_db()
        with db.transaction():
            return db.execute(sql, params)


@pytest.fixture
def world(app, user_id, make_user):
    """A published exam with a hidden test, a session for STUDENT and one for another student."""
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    other_student = make_user("student")
    with app.app_context():
        exam = Exam.create(teacher, "Integrity exam", 60, status="published")
        question = Question.create(exam.id, teacher, "Reverse", "S", points=10)
        CaseRow.create(question.id, HIDDEN_STDIN, HIDDEN_EXPECTED, is_hidden=True)
        db = get_db()
        with db.transaction():
            session_id = db.execute(
                "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at)"
                " VALUES (%s, %s, %s, %s)",
                (exam.id, student, STARTED, DEADLINE))
            other_session_id = db.execute(
                "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at)"
                " VALUES (%s, %s, %s, %s)",
                (exam.id, other_student, STARTED, DEADLINE))
    return {"exam": exam.id, "question": question.id, "session": session_id,
            "other_session": other_session_id, "other_student": other_student}


def post_event(client, session_id, payload):
    return client.post(f"/api/sessions/{session_id}/events", json=payload)


def event_rows(app, session_id):
    with app.app_context():
        return list(get_db().fetch_all(
            "SELECT * FROM integrity_events WHERE session_id = %s ORDER BY id",
            (session_id,)))


def assert_hidden_absent(response):
    text = response.get_data(as_text=True)
    assert HIDDEN_STDIN not in text
    assert HIDDEN_EXPECTED not in text


@pytest.mark.parametrize("event_type", IntegrityEvent.EVENT_TYPES)
def test_each_type_is_stored_with_the_server_clock(app, client, login, world, event_type,
                                                    monkeypatch):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    response = post_event(client, world["session"],
                          {"type": event_type, "detail": "reported by the workspace"})

    assert response.status_code == 201
    assert response.get_json() == {}
    assert_hidden_absent(response)

    rows = event_rows(app, world["session"])
    assert len(rows) == 1
    assert rows[0]["event_type"] == event_type
    assert rows[0]["detail"] == "reported by the workspace"
    assert rows[0]["occurred_at"] == NOW


def test_detail_is_optional(app, client, login, world, monkeypatch):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    response = post_event(client, world["session"], {"type": "tab_blur"})

    assert response.status_code == 201
    rows = event_rows(app, world["session"])
    assert [(row["event_type"], row["detail"]) for row in rows] == [("tab_blur", None)]


@pytest.mark.parametrize("payload", [
    {},
    {"type": ""},
    {"type": None},
    {"type": 42},
    {"type": "copy_paste"},
    {"type": "TAB_BLUR"},
    {"type": "tab_blur", "detail": 5},
    {"type": "tab_blur", "detail": ["a"]},
    {"type": "tab_blur", "detail": {"note": "x"}},
    {"type": "tab_blur", "detail": "x" * 256},
])
def test_invalid_payload_is_400_and_stores_nothing(app, client, login, world, payload,
                                                    monkeypatch):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    response = post_event(client, world["session"], payload)

    assert response.status_code == 400
    assert response.get_json()["message"]
    assert_hidden_absent(response)
    assert event_rows(app, world["session"]) == []


def test_a_non_object_body_is_400(client, login, world, monkeypatch):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    response = client.post(f"/api/sessions/{world['session']}/events", json=["tab_blur"])

    assert response.status_code == 400
    assert "JSON object" in response.get_json()["message"]


def test_detail_of_exactly_255_characters_is_accepted(app, client, login, world, monkeypatch):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    detail = "d" * 255
    response = post_event(client, world["session"], {"type": "paste_attempt", "detail": detail})

    assert response.status_code == 201
    assert event_rows(app, world["session"])[0]["detail"] == detail


def test_another_students_session_is_403(app, client, login, world, monkeypatch):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    response = post_event(client, world["other_session"], {"type": "tab_blur"})

    assert response.status_code == 403
    assert event_rows(app, world["other_session"]) == []


def test_missing_session_is_404(client, login, monkeypatch):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    assert post_event(client, 99999, {"type": "tab_blur"}).status_code == 404


@pytest.mark.parametrize("person", [TEACHER, ADMIN])
def test_teacher_and_admin_are_403(app, client, login, world, person, monkeypatch):
    set_now(monkeypatch, NOW)
    login(person)
    response = post_event(client, world["session"], {"type": "tab_blur"})

    assert response.status_code == 403
    assert event_rows(app, world["session"]) == []


def test_visitor_is_401(app, client, world, monkeypatch):
    set_now(monkeypatch, NOW)
    response = post_event(client, world["session"], {"type": "tab_blur"})

    assert response.status_code == 401
    assert event_rows(app, world["session"]) == []


def test_works_after_the_deadline_and_after_the_session_is_submitted(app, client, login, world,
                                                                     monkeypatch):
    login(STUDENT)
    set_now(monkeypatch, DEADLINE + timedelta(minutes=30))
    late = post_event(client, world["session"], {"type": "reconnect", "detail": "back online"})
    assert late.status_code == 201

    run_sql(app, "UPDATE exam_sessions SET status = 'submitted', submitted_at = %s"
                 " WHERE id = %s", (DEADLINE, world["session"]))
    set_now(monkeypatch, DEADLINE + timedelta(minutes=45))
    after_submit = post_event(client, world["session"], {"type": "reconnect"})
    assert after_submit.status_code == 201
    assert_hidden_absent(after_submit)

    rows = event_rows(app, world["session"])
    assert [(row["event_type"], row["detail"]) for row in rows] == [
        ("reconnect", "back online"), ("reconnect", None)]
    assert [row["occurred_at"] for row in rows] == [
        DEADLINE + timedelta(minutes=30), DEADLINE + timedelta(minutes=45)]

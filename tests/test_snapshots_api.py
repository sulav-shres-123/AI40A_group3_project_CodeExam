"""US-19 (2-3/4): saving and restoring code through the API."""
from datetime import datetime, timedelta

import pytest

from app.database import get_db
from app.models.exam import Exam
from app.models.question import Question
from tests.conftest import STUDENT, TEACHER

STARTED = datetime(2026, 12, 10, 9, 0)
DEADLINE = STARTED + timedelta(minutes=60)
BEFORE = STARTED + timedelta(minutes=5)
AFTER = DEADLINE + timedelta(seconds=1)


def set_now(monkeypatch, moment):
    monkeypatch.setattr("app.services.clock.now", lambda: moment)


def url(world, question=None, session=None):
    return (f"/api/sessions/{session or world['session']}/questions/"
            f"{question or world['question']}/code")


@pytest.fixture
def world(app, user_id, make_user):
    """One exam with a question, a session for STUDENT and one for another student."""
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    other = make_user("student")
    with app.app_context():
        exam = Exam.create(teacher, "Snapshots", 60, status="published")
        question = Question.create(exam.id, teacher, "Reverse", "Write it backwards.")
        other_exam = Exam.create(teacher, "Other", 30, status="published")
        foreign = Question.create(other_exam.id, teacher, "Foreign", "Secret")
        db = get_db()
        with db.transaction():
            session = db.execute(
                "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at)"
                " VALUES (%s, %s, %s, %s)", (exam.id, student, STARTED, DEADLINE))
            other_session = db.execute(
                "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at)"
                " VALUES (%s, %s, %s, %s)", (exam.id, other, STARTED, DEADLINE))
    return {"session": session, "question": question.id, "foreign": foreign.id,
            "other": other, "other_session": other_session}


def login_other(client, app, world):
    with app.app_context():
        email = get_db().fetch_one("SELECT email FROM users WHERE id = %s",
                                   (world["other"],))["email"]
    client.post("/login", data={"email": email, "password": "extra-pass-1"})


def save(client, world, code="print(1)", question=None, session=None):
    return client.put(url(world, question, session), json={"code": code})


def snapshot_rows(app):
    with app.app_context():
        return list(get_db().fetch_all("SELECT * FROM code_snapshots ORDER BY id"))


def test_save_is_201_and_stores_one_snapshot(app, client, login, world, monkeypatch):
    set_now(monkeypatch, BEFORE)
    login(STUDENT)

    response = save(client, world, code="x = 1")

    assert response.status_code == 201
    body = response.get_json()
    assert body["saved_at"].startswith("2026-12-10T09:05:00")
    assert body["seconds_remaining"] == 3300
    rows = snapshot_rows(app)
    assert len(rows) == 1
    assert rows[0]["code"] == "x = 1"


@pytest.mark.parametrize("payload", [
    {}, {"code": ""}, {"code": "   "}, {"code": 5}, {"code": "x" * 20001},
])
def test_bad_code_is_400_and_stores_nothing(app, client, login, world, monkeypatch, payload):
    set_now(monkeypatch, BEFORE)
    login(STUDENT)

    response = client.put(url(world), json=payload)

    assert response.status_code == 400
    assert "code" in response.get_json()["fields"]
    assert snapshot_rows(app) == []


def test_question_from_another_exam_is_404(client, login, world, monkeypatch):
    set_now(monkeypatch, BEFORE)
    login(STUDENT)

    assert save(client, world, question=world["foreign"]).status_code == 404


def test_another_students_session_is_403(app, client, world, monkeypatch):
    set_now(monkeypatch, BEFORE)
    login_other(client, app, world)

    assert save(client, world).status_code == 403


def test_one_second_after_the_deadline_is_409_and_stores_nothing(app, client, login, world,
                                                                 monkeypatch):
    set_now(monkeypatch, AFTER)
    login(STUDENT)

    response = save(client, world)

    assert response.status_code == 409
    assert response.get_json()["message"] == "Time is up."
    assert snapshot_rows(app) == []


def test_teacher_and_visitor_cannot_save(client, login, world, monkeypatch):
    set_now(monkeypatch, BEFORE)

    assert save(client, world).status_code == 401     # visitor
    login(TEACHER)
    assert save(client, world).status_code == 403


def test_get_returns_the_newest_code(client, login, world, monkeypatch):
    set_now(monkeypatch, BEFORE)
    login(STUDENT)
    save(client, world, code="first")
    save(client, world, code="second")

    response = client.get(url(world))

    assert response.status_code == 200
    assert response.get_json()["code"] == "second"


def test_get_before_any_save_is_404(client, login, world, monkeypatch):
    set_now(monkeypatch, BEFORE)
    login(STUDENT)

    response = client.get(url(world))

    assert response.status_code == 404
    assert response.get_json()["message"] == "No saved code yet."


def test_get_is_403_for_another_student_and_404_for_a_missing_session(app, client, world,
                                                                    monkeypatch):
    set_now(monkeypatch, BEFORE)
    login_other(client, app, world)

    assert client.get(url(world, session=999999)).status_code == 404
    assert client.get(url(world)).status_code == 403


def test_get_still_works_after_the_deadline_and_after_submitting(app, client, login, world,
                                                                monkeypatch):
    set_now(monkeypatch, BEFORE)
    login(STUDENT)
    save(client, world, code="last words")

    set_now(monkeypatch, AFTER)
    assert client.get(url(world)).status_code == 200

    with app.app_context():
        db = get_db()
        with db.transaction():
            db.execute("UPDATE exam_sessions SET status = 'submitted' WHERE id = %s",
                       (world["session"],))
    response = client.get(url(world))
    assert response.status_code == 200
    assert response.get_json()["code"] == "last words"


def test_teacher_and_visitor_cannot_get(client, login, world, monkeypatch):
    set_now(monkeypatch, BEFORE)

    assert client.get(url(world)).status_code == 401
    login(TEACHER)
    assert client.get(url(world)).status_code == 403

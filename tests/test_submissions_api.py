"""US-20 (2/6): queueing a submission. The endpoint only stores a queued row."""
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from app.database import get_db
from app.models.exam import Exam
from app.models.question import Question
from tests.conftest import ADMIN, STUDENT, TEACHER

STARTED = datetime(2026, 12, 8, 9, 0)
DEADLINE = STARTED + timedelta(minutes=60)
BEFORE_DEADLINE = STARTED + timedelta(minutes=5)

HIDDEN_STDIN = "hidden-input-zq81x"
HIDDEN_EXPECTED = "hidden-output-vk27m"
CONTROLLER_FILE = Path(__file__).resolve().parent.parent / "app/controllers/api/submissions_api.py"


def set_now(monkeypatch, moment):
    monkeypatch.setattr("app.services.clock.now", lambda: moment)


def run_sql(app, sql, params=()):
    with app.app_context():
        db = get_db()
        with db.transaction():
            return db.execute(sql, params)


@pytest.fixture
def world(app, user_id, make_user):
    """A published exam with one tested question and one untested question, a session for
    STUDENT and a session for another student."""
    from app.models.test_case import TestCase as TestCaseRow

    teacher, student = user_id(TEACHER), user_id(STUDENT)
    other_student = make_user("student")
    with app.app_context():
        exam = Exam.create(teacher, "Midterm", 60, status="published")
        question = Question.create(exam.id, teacher, "Reverse", "S", points=10)
        TestCaseRow.create(question.id, "1 2", "3", is_hidden=False)
        TestCaseRow.create(question.id, HIDDEN_STDIN, HIDDEN_EXPECTED, is_hidden=True)
        untested = Question.create(exam.id, teacher, "No tests", "S")
        other_exam = Exam.create(teacher, "Other", 30, status="published")
        foreign = Question.create(other_exam.id, teacher, "Foreign", "Secret")
        ids = {"exam": exam.id, "question": question.id, "untested": untested.id,
               "foreign": foreign.id}
    session = run_sql(
        app,
        "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at) "
        "VALUES (%s, %s, %s, %s)",
        (ids["exam"], student, STARTED, DEADLINE))
    other_session = run_sql(
        app,
        "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at) "
        "VALUES (%s, %s, %s, %s)",
        (ids["exam"], other_student, STARTED, DEADLINE))
    ids.update(student=student, other_student=other_student, session=session,
               other_session=other_session)
    return ids


def login_other_student(client, app, world):
    with app.app_context():
        email = get_db().fetch_one("SELECT email FROM users WHERE id = %s",
                                   (world["other_student"],))["email"]
    client.post("/login", data={"email": email, "password": "extra-pass-1"})


def submit(client, world, code="def f(): return 1", session=None, question=None):
    return client.post("/api/submissions", json={
        "session_id": session if session is not None else world["session"],
        "question_id": question if question is not None else world["question"],
        "code": code,
    })


def submission_rows(app):
    with app.app_context():
        return list(get_db().fetch_all("SELECT * FROM submissions ORDER BY id"))


def test_valid_submit_is_202_and_queues_one_row(app, client, login, world, monkeypatch):
    set_now(monkeypatch, BEFORE_DEADLINE)
    login(STUDENT)
    response = submit(client, world)
    assert response.status_code == 202
    body = response.get_json()
    assert set(body) == {"submission_id", "status"}
    assert body["status"] == "queued"
    stored = submission_rows(app)
    assert len(stored) == 1
    assert stored[0]["id"] == body["submission_id"]
    assert stored[0]["status"] == "queued"
    assert stored[0]["code"] == "def f(): return 1"


@pytest.mark.parametrize("payload", [
    {},
    {"session_id": 1, "question_id": 1},
    {"session_id": "x", "question_id": 1, "code": "c"},
    {"session_id": 1, "question_id": "x", "code": "c"},
    {"session_id": 1, "question_id": 1, "code": ""},
    {"session_id": 1, "question_id": 1, "code": 12},
    {"session_id": 1, "question_id": 1, "code": "x" * 20001},
])
def test_bad_input_is_400(client, login, world, monkeypatch, payload):
    set_now(monkeypatch, BEFORE_DEADLINE)
    login(STUDENT)
    response = client.post("/api/submissions", json=payload)
    assert response.status_code == 400
    assert "message" in response.get_json()


def test_another_students_session_is_403(app, client, login, world, monkeypatch):
    set_now(monkeypatch, BEFORE_DEADLINE)
    login_other_student(client, app, world)
    response = submit(client, world)
    assert response.status_code == 403
    assert submission_rows(app) == []


def test_missing_session_is_404(client, login, world, monkeypatch):
    set_now(monkeypatch, BEFORE_DEADLINE)
    login(STUDENT)
    assert submit(client, world, session=99999).status_code == 404


def test_question_from_another_exam_is_404(app, client, login, world, monkeypatch):
    set_now(monkeypatch, BEFORE_DEADLINE)
    login(STUDENT)
    response = submit(client, world, question=world["foreign"])
    assert response.status_code == 404
    assert "Secret" not in response.get_data(as_text=True)
    assert submission_rows(app) == []


def test_second_submit_while_queued_is_409(app, client, login, world, monkeypatch):
    set_now(monkeypatch, BEFORE_DEADLINE)
    login(STUDENT)
    assert submit(client, world).status_code == 202
    response = submit(client, world, code="second")
    assert response.status_code == 409
    assert len(submission_rows(app)) == 1


def test_question_without_tests_is_409(app, client, login, world, monkeypatch):
    set_now(monkeypatch, BEFORE_DEADLINE)
    login(STUDENT)
    response = submit(client, world, question=world["untested"])
    assert response.status_code == 409
    assert submission_rows(app) == []


@pytest.mark.parametrize("moment", [DEADLINE, DEADLINE + timedelta(minutes=5)])
def test_at_or_after_the_deadline_is_409_and_nothing_is_stored(app, client, login, world,
                                                               monkeypatch, moment):
    set_now(monkeypatch, moment)
    login(STUDENT)
    response = submit(client, world)
    assert response.status_code == 409
    assert response.get_json()["message"] == "Time is up."
    assert submission_rows(app) == []


def test_teacher_and_admin_are_403(client, login, world, monkeypatch):
    set_now(monkeypatch, BEFORE_DEADLINE)
    for person in (TEACHER, ADMIN):
        login(person)
        assert submit(client, world).status_code == 403


def test_visitor_is_401(client, world):
    assert submit(client, world).status_code == 401


def test_response_never_contains_hidden_test_data(client, login, world, monkeypatch):
    set_now(monkeypatch, BEFORE_DEADLINE)
    login(STUDENT)
    text = submit(client, world).get_data(as_text=True)
    assert HIDDEN_STDIN not in text
    assert HIDDEN_EXPECTED not in text


def test_controller_never_talks_to_the_sandbox():
    source = CONTROLLER_FILE.read_text(encoding="utf-8").lower()
    assert "sandbox" not in source
    assert "run_tests" not in source


def test_submit_still_202_when_the_sandbox_is_down(client, login, world, monkeypatch):
    set_now(monkeypatch, BEFORE_DEADLINE)

    def boom(*args, **kwargs):
        raise AssertionError("the request must never run student code")

    monkeypatch.setattr("app.services.sandbox.run_tests", boom)
    login(STUDENT)
    assert submit(client, world).status_code == 202

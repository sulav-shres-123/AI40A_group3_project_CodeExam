"""US-13 (backend): the shared in-exam session check, and the question list and detail for
the exam sidebar. Hidden tests never reach the student; only their count does."""
import json
from datetime import datetime, timedelta

import pytest

from app.database import get_db
from app.models.exam import Exam
from app.models.exam_session import ExamSession
from app.models.question import Question
from app.models.school_class import SchoolClass
from app.services.sessions import SessionRefused, question_status, require_active_session
from tests.conftest import ADMIN, STUDENT, TEACHER

OPENS = datetime(2026, 12, 10, 9, 0)
CLOSES = datetime(2026, 12, 10, 12, 0)
STARTED = OPENS + timedelta(minutes=10)
DEADLINE = STARTED + timedelta(minutes=60)


# ---------- helpers ----------

def set_now(monkeypatch, moment):
    monkeypatch.setattr("app.services.clock.now", lambda: moment)


def run_sql(app, sql, params=()):
    with app.app_context():
        db = get_db()
        with db.transaction():
            return db.execute(sql, params)


def add_session(app, exam_id, student_id, status="active"):
    return run_sql(app, "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at,"
                        " status) VALUES (%s, %s, %s, %s, %s)",
                   (exam_id, student_id, STARTED, DEADLINE, status))


@pytest.fixture
def world(app, user_id, make_user):
    """A published exam assigned to class A (STUDENT and other_student are in it), and an
    active session for STUDENT. Questions are added by the tests that need them."""
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    other_student = make_user("student")
    with app.app_context():
        exam = Exam.create(teacher, "Midterm", 60, opens_at=OPENS, closes_at=CLOSES,
                           status="published")
        class_a = SchoolClass.create("CS200", "A", teacher)
        class_a.add_student(student)
        class_a.add_student(other_student)
        db = get_db()
        with db.transaction():
            db.execute("INSERT INTO exam_classes (exam_id, class_id) VALUES (%s, %s)",
                       (exam.id, class_a.id))
    session = add_session(app, exam.id, student)
    return {"exam": exam.id, "teacher": teacher, "student": student,
            "other_student": other_student, "session": session}


def refusal(app, session_id, student_id):
    """Run require_active_session. Returns (status, message) of the refusal, or None."""
    with app.app_context():
        try:
            require_active_session(session_id, student_id)
        except SessionRefused as refused:
            return refused.status, refused.message
    return None


# ---------- require_active_session ----------

def test_own_active_session_before_the_deadline_is_allowed(app, world, monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    with app.app_context():
        session = require_active_session(world["session"], world["student"])
    assert session.id == world["session"]


def test_missing_session_is_404(app, world, monkeypatch):
    set_now(monkeypatch, STARTED)
    assert refusal(app, 99999, world["student"]) == (404, "Session not found.")


def test_another_students_session_is_403(app, world, monkeypatch):
    set_now(monkeypatch, STARTED)
    assert refusal(app, world["session"], world["other_student"]) == \
        (403, "This isn't your session.")


@pytest.mark.parametrize("status", ["submitted", "expired"])
def test_session_that_is_not_active_is_409(app, world, monkeypatch, status):
    set_now(monkeypatch, STARTED)
    run_sql(app, "UPDATE exam_sessions SET status = %s WHERE id = %s", (status, world["session"]))
    assert refusal(app, world["session"], world["student"]) == \
        (409, "This exam session has ended.")


@pytest.mark.parametrize("moment", [DEADLINE, DEADLINE + timedelta(hours=1)])
def test_at_or_after_the_deadline_is_409_and_status_is_unchanged(app, world, monkeypatch, moment):
    set_now(monkeypatch, moment)
    assert refusal(app, world["session"], world["student"]) == (409, "Time is up.")
    with app.app_context():
        row = get_db().fetch_one("SELECT status FROM exam_sessions WHERE id = %s",
                                 (world["session"],))
    assert row["status"] == "active"      # US-19 changes the status, not this check


def test_one_second_before_the_deadline_is_allowed(app, world, monkeypatch):
    set_now(monkeypatch, DEADLINE - timedelta(seconds=1))
    assert refusal(app, world["session"], world["student"]) is None


# ---------- question_status ----------

def test_question_status_is_not_started_for_now(app, world):
    with app.app_context():
        question = Question.create(world["exam"], world["teacher"], "Q", "Statement")
        session = ExamSession.find_by_id(world["session"])
        assert question_status(session, question) == "not_started"


# ---------- endpoints: GET /api/sessions/<id>/questions[/<question_id>] ----------

HIDDEN_STDIN = "hidden-input-zq81x"
HIDDEN_EXPECTED = "hidden-output-vk27m"


@pytest.fixture
def questions(app, world):
    """Three questions created out of order, so the list must sort by position. The first
    one has a sample test and a hidden test with distinctive strings."""
    from app.models.test_case import TestCase
    with app.app_context():
        third = Question.create(world["exam"], world["teacher"], "Third", "S3", position=3,
                                points=5)
        first = Question.create(world["exam"], world["teacher"], "First", "S1", "def f():",
                                position=1, points=10)
        second = Question.create(world["exam"], world["teacher"], "Second", "S2", position=2,
                                 points=7.5)
        TestCase.create(first.id, "1 2", "3", is_hidden=False)
        TestCase.create(first.id, HIDDEN_STDIN, HIDDEN_EXPECTED, is_hidden=True)
    return {"first": first.id, "second": second.id, "third": third.id}


def list_url(world):
    return f"/api/sessions/{world['session']}/questions"


def detail_url(world, question_id):
    return f"/api/sessions/{world['session']}/questions/{question_id}"


def login_other_student(client, app, world):
    with app.app_context():
        email = get_db().fetch_one("SELECT email FROM users WHERE id = %s",
                                   (world["other_student"],))["email"]
    client.post("/login", data={"email": email, "password": "extra-pass-1"})


def test_list_is_numbered_in_position_order(client, login, world, questions, monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    response = client.get(list_url(world))
    assert response.status_code == 200
    assert response.get_json() == [
        {"id": questions["first"], "number": 1, "title": "First", "points": 10.0,
         "status": "not_started"},
        {"id": questions["second"], "number": 2, "title": "Second", "points": 7.5,
         "status": "not_started"},
        {"id": questions["third"], "number": 3, "title": "Third", "points": 5.0,
         "status": "not_started"},
    ]


def test_list_has_no_question_content(client, login, world, questions, monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    text = client.get(list_url(world)).get_data(as_text=True)
    assert "def f():" not in text
    assert HIDDEN_STDIN not in text


def test_exam_with_no_questions_gives_an_empty_list(client, login, world, monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    assert client.get(list_url(world)).get_json() == []


def test_detail_has_sample_tests_and_only_a_hidden_count(client, login, world, questions,
                                                         monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    response = client.get(detail_url(world, questions["first"]))
    assert response.status_code == 200
    body = response.get_json()
    assert body["id"] == questions["first"]
    assert body["title"] == "First"
    assert body["statement"] == "S1"
    assert body["starter_code"] == "def f():"
    assert [(t["stdin"], t["expected_output"]) for t in body["sample_tests"]] == [("1 2", "3")]
    assert body["hidden_test_count"] == 1
    dumped = json.dumps(body)
    assert HIDDEN_STDIN not in dumped
    assert HIDDEN_EXPECTED not in dumped
    assert HIDDEN_STDIN not in response.get_data(as_text=True)


def test_detail_includes_the_latest_submission_progress(app, client, login, world, questions,
                                                        monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    submission_id = run_sql(
        app,
        "INSERT INTO submissions (session_id, question_id, code, submitted_at, status)"
        " VALUES (%s, %s, %s, %s, 'queued')",
        (world["session"], questions["first"], "print(1)", STARTED + timedelta(minutes=1)))
    login(STUDENT)

    body = client.get(detail_url(world, questions["first"])).get_json()
    assert body["submission"] == {
        "id": submission_id, "status": "queued", "auto_score": None,
        "tests_passed": None, "tests_total": None}


def test_detail_without_a_submission_has_no_progress(client, login, world, questions,
                                                     monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    assert "submission" not in client.get(detail_url(world, questions["first"])).get_json()


def test_question_from_another_exam_is_404(app, client, login, world, questions, monkeypatch):
    with app.app_context():
        other_exam = Exam.create(world["teacher"], "Other", 30, opens_at=OPENS,
                                 closes_at=CLOSES, status="published")
        foreign = Question.create(other_exam.id, world["teacher"], "Foreign", "Secret S")
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    response = client.get(detail_url(world, foreign.id))
    assert response.status_code == 404
    assert "Secret S" not in response.get_data(as_text=True)


def test_missing_question_is_404(client, login, world, monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    assert client.get(detail_url(world, 99999)).status_code == 404


@pytest.mark.parametrize("which", ["list", "detail"])
def test_another_students_session_is_403(app, client, world, questions, monkeypatch, which):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login_other_student(client, app, world)
    url = list_url(world) if which == "list" else detail_url(world, questions["first"])
    response = client.get(url)
    assert response.status_code == 403
    assert "S1" not in response.get_data(as_text=True)


@pytest.mark.parametrize("which", ["list", "detail"])
def test_missing_session_is_404_on_the_api(client, login, world, questions, monkeypatch, which):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    url = "/api/sessions/99999/questions"
    if which == "detail":
        url += f"/{questions['first']}"
    assert client.get(url).status_code == 404


@pytest.mark.parametrize("which", ["list", "detail"])
def test_after_the_deadline_is_409(client, login, world, questions, monkeypatch, which):
    set_now(monkeypatch, DEADLINE + timedelta(seconds=1))
    login(STUDENT)
    url = list_url(world) if which == "list" else detail_url(world, questions["first"])
    response = client.get(url)
    assert response.status_code == 409
    assert response.get_json()["message"] == "Time is up."


@pytest.mark.parametrize("which", ["list", "detail"])
def test_submitted_session_is_409(app, client, login, world, questions, monkeypatch, which):
    run_sql(app, "UPDATE exam_sessions SET status = 'submitted' WHERE id = %s",
            (world["session"],))
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    url = list_url(world) if which == "list" else detail_url(world, questions["first"])
    response = client.get(url)
    assert response.status_code == 409
    assert response.get_json()["message"] == "This exam session has ended."


@pytest.mark.parametrize("person", [TEACHER, ADMIN])
@pytest.mark.parametrize("which", ["list", "detail"])
def test_teachers_and_admins_get_403(client, login, world, questions, monkeypatch, person, which):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(person)
    url = list_url(world) if which == "list" else detail_url(world, questions["first"])
    assert client.get(url).status_code == 403


@pytest.mark.parametrize("which", ["list", "detail"])
def test_visitor_gets_401(client, world, questions, which):
    url = list_url(world) if which == "list" else detail_url(world, questions["first"])
    assert client.get(url).status_code == 401


# ---------- the workspace page (US-13 frontend) ----------

def workspace_url(world):
    return f"/student/sessions/{world['session']}/workspace"


def test_legacy_workspace_url_opens_the_running_session(client, login, world, questions,
                                                        monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    response = client.get("/student/exam-workspace")
    assert response.status_code == 200
    assert f'data-session-id="{world["session"]}"' in response.get_data(as_text=True)


def test_legacy_workspace_url_without_a_session_still_renders(
        app, client, login, world, questions, monkeypatch):
    run_sql(app, "UPDATE exam_sessions SET status = 'submitted' WHERE id = %s",
            (world["session"],))
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    response = client.get("/student/exam-workspace")
    assert response.status_code == 200
    assert 'data-session-id=""' in response.get_data(as_text=True)


def test_workspace_page_passes_the_session_time_and_exam_title(
        client, login, world, questions, monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    response = client.get(workspace_url(world))
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert f'data-session-id="{world["session"]}"' in html
    assert 'data-exam-title="Midterm"' in html
    assert "data-seconds-left=" in html


def test_workspace_page_sends_another_student_to_the_dashboard(
        app, client, world, questions, monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login_other_student(client, app, world)
    response = client.get(workspace_url(world))
    assert response.status_code == 302
    assert response.headers["Location"] == "/student/dashboard"


def test_workspace_page_after_the_deadline_sends_the_student_to_the_dashboard(
        client, login, world, questions, monkeypatch):
    set_now(monkeypatch, DEADLINE + timedelta(minutes=1))
    login(STUDENT)
    assert client.get(workspace_url(world)).status_code == 302


def test_workspace_page_missing_session_sends_the_student_to_the_dashboard(
        client, login, world, monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    assert client.get("/student/sessions/99999/workspace").status_code == 302


@pytest.mark.parametrize("person", [TEACHER, ADMIN])
def test_workspace_page_teachers_and_admins_get_403(client, login, world, person):
    login(person)
    assert client.get(workspace_url(world)).status_code == 403


def test_workspace_page_visitors_are_sent_to_login(client, world):
    response = client.get(workspace_url(world))
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]




# ---------- US-14: locked-down editor (server side) ----------

def test_starter_code_is_returned_exactly(app, client, login, world, monkeypatch):
    """The editor must show exactly what the teacher typed: indentation, blank lines and
    trailing newlines all survive the trip through the database and the API."""
    starter = "class Solution:\n    def f(self, x):\n        # your code here\n        pass\n\n"
    with app.app_context():
        question = Question.create(world["exam"], world["teacher"], "Q", "S", starter,
                                   position=1)
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    response = client.get(detail_url(world, question.id))
    assert response.status_code == 200
    assert response.get_json()["starter_code"] == starter


def test_workspace_page_has_no_ai_assistant(client, login, world, questions, monkeypatch):
    """The exam page must not include the AI hint panel or call the AI API (US-14 / US-36)."""
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    response = client.get(workspace_url(world))
    assert response.status_code == 200
    html = response.get_data(as_text=True).lower()
    assert "ai_assistant" not in html
    assert "/api/ai/" not in html




def test_workspace_page_has_the_editor_container_and_loader(client, login, world, questions, monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    html = client.get(workspace_url(world)).get_data(as_text=True)
    assert 'id="editor"' in html                 # Monaco mounts here
    assert "monaco-editor@" in html              # pinned version, not "latest"
    assert "js/editor.js" in html

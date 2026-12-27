"""US-15 live console: Run code runs Python in the browser with Pyodide.

The browser only lets input() pause (SharedArrayBuffer) on a cross-origin isolated page,
so the exam workspace and the console worker must be sent with COOP + COEP headers, and
no other page should be. The page also tells the console where Pyodide and the worker are.
Grading is not involved: Run tests and Submit still go to Judge0 (tested elsewhere).
"""
from datetime import datetime, timedelta

import pytest

from app.database import get_db
from app.models.exam import Exam
from app.models.question import Question
from app.models.school_class import SchoolClass
from tests.conftest import STUDENT, TEACHER

COOP = "Cross-Origin-Opener-Policy"
COEP = "Cross-Origin-Embedder-Policy"
NOW = datetime(2026, 12, 10, 9, 20)


def assert_isolated(response):
    assert response.headers.get(COOP) == "same-origin"
    assert response.headers.get(COEP) == "require-corp"


def assert_not_isolated(response):
    assert COOP not in response.headers
    assert COEP not in response.headers


@pytest.fixture
def session_id(app, user_id, monkeypatch):
    """An active session for STUDENT in a one-question exam, at NOW."""
    monkeypatch.setattr("app.services.clock.now", lambda: NOW)
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    with app.app_context():
        exam = Exam.create(teacher, "Midterm", 60, opens_at=NOW - timedelta(hours=1),
                           closes_at=NOW + timedelta(hours=3), status="published")
        Question.create(exam.id, teacher, "Add", "Print a + b.", position=1, points=10)
        db = get_db()
        with db.transaction():
            return db.execute(
                "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at)"
                " VALUES (%s, %s, %s, %s)",
                (exam.id, student, NOW - timedelta(minutes=5), NOW + timedelta(minutes=55)))


# ---------------------------------------------------------------- the headers
def test_workspace_for_a_session_is_cross_origin_isolated(client, login, session_id):
    login(STUDENT)
    response = client.get(f"/student/sessions/{session_id}/workspace")
    assert response.status_code == 200
    assert_isolated(response)


def test_workspace_without_a_session_is_isolated_too(client, login):
    login(STUDENT)
    response = client.get("/student/exam-workspace")
    assert response.status_code == 200
    assert_isolated(response)


def test_the_console_worker_script_is_isolated(client):
    response = client.get("/static/js/python_worker.js")
    assert response.status_code == 200
    assert_isolated(response)
    assert b"solution.py" in response.data          # tracebacks name the student's file


@pytest.mark.parametrize("path", ["/static/js/python_console.js",
                                  "/static/js/exam_workspace.js",
                                  "/static/css/exam_workspace.css"])
def test_other_static_files_are_not_changed(client, path):
    assert_not_isolated(client.get(path))


def test_other_pages_are_not_isolated(client, login):
    login(STUDENT)
    for path in ("/student/dashboard", "/student/exams", "/login"):
        assert_not_isolated(client.get(path))


def test_an_ended_session_still_redirects_without_the_headers(client, app, login, session_id):
    with app.app_context():
        db = get_db()
        with db.transaction():
            db.execute("UPDATE exam_sessions SET status = 'submitted' WHERE id = %s",
                       (session_id,))
    login(STUDENT)
    response = client.get(f"/student/sessions/{session_id}/workspace")
    assert response.status_code == 302
    assert_not_isolated(response)


# ---------------------------------------------------------------- what the page carries
def test_workspace_page_sets_up_the_live_console(client, login, session_id):
    login(STUDENT)
    html = client.get(f"/student/sessions/{session_id}/workspace").get_data(as_text=True)
    assert 'data-pyodide-url="https://cdn.jsdelivr.net/pyodide/v0.27.7/full/"' in html
    assert 'data-python-worker="/static/js/python_worker.js"' in html
    assert 'data-run-time-limit="2' in html          # the Judge0 CPU limit used for grading
    assert "js/python_console.js" in html
    assert 'id="consoleResizer"' in html
    # The console script must load before the workspace script that uses it.
    assert html.index("js/python_console.js") < html.index("js/exam_workspace.js")


def test_pyodide_location_comes_from_the_config(app, client, login, session_id):
    app.config["PYODIDE_INDEX_URL"] = "/static/vendor/pyodide/"
    login(STUDENT)
    html = client.get(f"/student/sessions/{session_id}/workspace").get_data(as_text=True)
    assert 'data-pyodide-url="/static/vendor/pyodide/"' in html


def test_teachers_still_cannot_open_the_workspace(client, login):
    login(TEACHER)
    assert client.get("/student/exam-workspace").status_code in (302, 403)


def test_workspace_shows_the_real_class_exam_and_limits(app, client, login, user_id,
                                                             session_id):
    app.config.update(JUDGE0_CPU_TIME_LIMIT=3.0, JUDGE0_WALL_TIME_LIMIT=7.5,
                      JUDGE0_MEMORY_LIMIT_KB=256000, JUDGE0_MAX_PROCESSES=12)
    with app.app_context():
        exam = Exam.find_one_where(title="Midterm")
        mine = SchoolClass.create("AI400", "A", user_id(TEACHER))
        mine.add_student(user_id(STUDENT))
        not_mine = SchoolClass.create("SE300", "B", user_id(TEACHER))
        exam.set_classes([mine.id, not_mine.id])
    login(STUDENT)
    html = client.get(f"/student/sessions/{session_id}/workspace").get_data(as_text=True)
    assert "AI400 A</span>" in html and "SE300" not in html   # #29: "Name Section" everywhere
    assert 'id="examTitle">Midterm</span>' in html
    assert "CS204" not in html and "Spring 2026" not in html
    # #62: one sentence states the limits (the duplicate table is gone)
    assert ("3 s of CPU time (7.5 s in all) and 256 MB of memory, with up to 12 processes."
            in html)
    assert 'id="examDialog"' in html

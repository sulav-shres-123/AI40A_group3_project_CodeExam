"""Teacher instructions and the tab-switch warning count on an exam.

The create-exam form always had these two fields, but the API did not store them. Now the
teacher's text is shown on the student's instructions page, and the exam screen reminds the
student after the chosen number of tab switches. The reminder is advisory only.
"""
from datetime import datetime

from app.database import get_db
from app.models.exam import Exam
from app.models.exam_session import ExamSession
from app.models.integrity_event import IntegrityEvent
from app.models.question import Question
from app.models.school_class import SchoolClass
from tests.conftest import STUDENT, TEACHER

OPENS = datetime(2026, 12, 10, 9, 0)
CLOSES = datetime(2026, 12, 10, 12, 0)


def _set_now(monkeypatch, moment):
    monkeypatch.setattr("app.services.clock.now", lambda: moment)


def _published_exam(app, user_id, **fields):
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    with app.app_context():
        exam = Exam.create(teacher, "Midterm", 60, opens_at=OPENS, closes_at=CLOSES,
                           status="published", **fields)
        Question.create(exam.id, teacher, "Sum", "Add two numbers", "", points=10)
        school_class = SchoolClass.create("CS200", "A", teacher)
        school_class.add_student(student)
        db = get_db()
        with db.transaction():
            db.execute("INSERT INTO exam_classes (exam_id, class_id) VALUES (%s, %s)",
                       (exam.id, school_class.id))
        return exam.id


# ---------- teacher API ----------

def test_create_stores_instructions_and_tab_warning(client, login):
    login(TEACHER)
    response = client.post("/api/exams", json={
        "title": "Quiz", "duration_minutes": 30,
        "instructions": "  No notes allowed.\nUse Python 3.  ", "tab_warning_after": 5})
    assert response.status_code == 201
    body = response.get_json()
    assert body["instructions"] == "No notes allowed.\nUse Python 3."
    assert body["tab_warning_after"] == 5

    shown = client.get(f"/api/exams/{body['id']}").get_json()
    assert shown["instructions"] == "No notes allowed.\nUse Python 3."
    assert shown["tab_warning_after"] == 5


def test_create_without_the_fields_uses_the_defaults(client, login):
    login(TEACHER)
    body = client.post("/api/exams", json={"title": "Quiz", "duration_minutes": 30}).get_json()
    assert body["instructions"] == ""
    assert body["tab_warning_after"] == 3


def test_invalid_values_are_rejected(client, login):
    login(TEACHER)
    bad = [
        {"tab_warning_after": 4},
        {"tab_warning_after": "3"},
        {"tab_warning_after": True},
        {"instructions": 12},
        {"instructions": "x" * 2001},
    ]
    for extra in bad:
        response = client.post("/api/exams",
                               json={"title": "Quiz", "duration_minutes": 30, **extra})
        assert response.status_code == 400, extra
        assert set(response.get_json()["fields"]) & {"tab_warning_after", "instructions"}


def test_instructions_can_still_change_after_students_start(
        app, client, login, user_id, monkeypatch):
    exam_id = _published_exam(app, user_id)
    _set_now(monkeypatch, datetime(2026, 12, 10, 9, 30))
    login(STUDENT)
    assert client.post(f"/api/exams/{exam_id}/start").status_code in (200, 201)

    login(TEACHER)
    response = client.patch(f"/api/exams/{exam_id}",
                            json={"instructions": "Question 2 had a typo.",
                                  "tab_warning_after": 0})
    assert response.status_code == 200
    assert response.get_json()["instructions"] == "Question 2 had a typo."
    assert response.get_json()["tab_warning_after"] == 0


# ---------- student pages ----------

def test_instructions_page_shows_the_teacher_text_escaped(
        app, client, login, user_id, monkeypatch):
    exam_id = _published_exam(app, user_id, instructions="<b>Closed book</b> exam")
    _set_now(monkeypatch, datetime(2026, 12, 10, 9, 30))
    login(STUDENT)

    page = client.get(f"/student/exams/{exam_id}/instructions").get_data(as_text=True)
    assert "From your teacher" in page
    assert "&lt;b&gt;Closed book&lt;/b&gt; exam" in page
    assert "<b>Closed book</b>" not in page
    api = client.get(f"/api/exams/{exam_id}/instructions").get_json()
    assert api["instructions"] == "<b>Closed book</b> exam"


def test_instructions_page_hides_the_section_when_there_is_no_text(
        app, client, login, user_id, monkeypatch):
    exam_id = _published_exam(app, user_id)
    _set_now(monkeypatch, datetime(2026, 12, 10, 9, 30))
    login(STUDENT)
    page = client.get(f"/student/exams/{exam_id}/instructions").get_data(as_text=True)
    assert "From your teacher" not in page


def test_submitted_exam_links_to_the_result(app, client, login, user_id, monkeypatch):
    exam_id = _published_exam(app, user_id)
    _set_now(monkeypatch, datetime(2026, 12, 10, 9, 30))
    login(STUDENT)
    client.post(f"/api/exams/{exam_id}/start")
    with app.app_context():
        session = ExamSession.find_for(exam_id, user_id(STUDENT))
        db = get_db()
        with db.transaction():
            db.execute("UPDATE exam_sessions SET status = 'submitted', submitted_at = %s WHERE id = %s",
                       (datetime(2026, 12, 10, 9, 45), session.id))

    page = client.get(f"/student/exams/{exam_id}/instructions").get_data(as_text=True)
    assert "You have already submitted this exam." in page
    assert 'id="view-result"' in page
    assert f"/student/exams/{exam_id}/result" in page


def test_workspace_gets_the_warning_count_and_past_switches(
        app, client, login, user_id, monkeypatch):
    exam_id = _published_exam(app, user_id, tab_warning_after=2)
    _set_now(monkeypatch, datetime(2026, 12, 10, 9, 30))
    login(STUDENT)
    session_id = client.post(f"/api/exams/{exam_id}/start").get_json()["session_id"]
    with app.app_context():
        db = get_db()
        with db.transaction():
            IntegrityEvent.create(session_id, "tab_blur", "Switched away")
            IntegrityEvent.create(session_id, "paste_attempt", "Pasted")

    page = client.get(f"/student/sessions/{session_id}/workspace").get_data(as_text=True)
    assert 'data-tab-warning-after="2"' in page
    assert 'data-tab-switches="1"' in page


def test_workspace_script_warns_without_blocking(client):
    script = client.get("/static/js/exam_workspace.js").get_data(as_text=True)
    assert "dataset.tabWarningAfter" in script
    assert "tabSwitches % warnAfter === 0" in script
    assert "Your code and timer are not affected." in script

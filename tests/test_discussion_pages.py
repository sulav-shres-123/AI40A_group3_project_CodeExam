"""US-34: the student discussion board page and its polling script."""
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from app.models.exam import Exam
from app.models.exam_session import ExamSession
from app.models.school_class import SchoolClass
from tests.conftest import STUDENT, TEACHER

JS_FILE = Path(__file__).resolve().parent.parent / "app" / "static" / "js" / "discussion.js"
NOW = datetime(2026, 12, 21, 10, 0)


@pytest.fixture
def student_class(app, user_id):
    with app.app_context():
        school_class = SchoolClass.create("CS200", "A", user_id(TEACHER))
        school_class.add_student(user_id(STUDENT))
        return school_class.id


def test_discussion_page_shows_the_board_for_an_enrolled_student(client, login, student_class):
    login(STUDENT)
    response = client.get("/student/discussion")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "<h1>Discussion</h1>" in html
    assert 'aria-current="page"' in html
    assert "discussion.css" in html
    assert "discussion.js" in html
    assert 'id="discussionBoard"' in html
    assert 'data-poll-seconds="5"' in html
    assert 'id="discussionClassSelect"' in html
    assert "CS200 – A" in html
    assert 'id="discussionForm"' in html
    assert 'id="discussionBody"' in html
    assert 'id="discussionQuestion"' in html
    assert 'id="discussionPosts"' in html
    assert "No question tag" in html


def test_discussion_page_is_paused_during_an_active_exam(app, client, login, monkeypatch):
    with app.app_context():
        from app.models.user import User
        teacher_id = User.find_by_email(TEACHER["email"]).id
        student_id = User.find_by_email(STUDENT["email"]).id
        school_class = SchoolClass.create("CS200", "A", teacher_id)
        school_class.add_student(student_id)
        exam = Exam.create(teacher_id, "Midterm", 60, status="published")
        ExamSession.create(exam.id, student_id, NOW - timedelta(minutes=5),
                           NOW + timedelta(minutes=55))
    monkeypatch.setattr("app.services.clock.now", lambda: NOW)
    login(STUDENT)
    response = client.get("/student/discussion")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Discussion is paused during an exam" in html
    assert "not available while you have an exam in progress" in html
    assert 'id="discussionForm"' not in html
    assert "discussion.js" not in html


def test_discussion_page_without_classes_explains_what_to_do(client, login):
    login(STUDENT)
    response = client.get("/student/discussion")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'id="discussionNoClasses"' in html
    assert "You aren't in any class yet" in html
    assert 'id="discussionForm"' not in html
    assert "discussion.js" in html


def test_discussion_js_polls_and_never_uses_inner_html():
    source = JS_FILE.read_text(encoding="utf-8")
    assert "/api/classes/" in source
    assert '"/discussion"' in source
    assert "setInterval" in source
    assert "data-poll-seconds" in source
    assert 'method: "POST"' in source
    assert "X-CSRFToken" in source
    assert "question_id" in source
    assert "textContent" in source
    assert "innerHTML" not in source

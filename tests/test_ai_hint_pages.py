"""US-35 pages: the hint panel and its script appear in practice, practice sets and homework,
and never on the exam page (no panel, no script, no call to the AI route)."""
from datetime import datetime, timedelta

import pytest

from app.models.exam import Exam
from app.models.exam_session import ExamSession
from app.models.homework_assignment import HomeworkAssignment
from app.models.practice_set import PracticeSet
from app.models.question import Question
from app.models.school_class import SchoolClass
from tests.conftest import STUDENT, TEACHER

NOW = datetime(2026, 12, 22, 10, 0)
AI_MARKERS = ('id="aiHintPanel"', "ai_hint.js", "ai_hint.css", "/api/ai/")


@pytest.fixture
def world(app, user_id, monkeypatch):
    monkeypatch.setattr("app.services.clock.now", lambda: NOW)
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    with app.app_context():
        school_class = SchoolClass.create("CS101", "A", teacher)
        school_class.add_student(student)
        practice = Question.create(None, teacher, "Double it", "Print n doubled.", points=5)
        practice_set = PracticeSet.create(teacher, "Warm-up set", school_class.id)
        practice_set.set_questions([practice.id])
        homework = HomeworkAssignment.create(teacher, school_class.id, "Week 1",
                                             NOW + timedelta(days=2))
        homework.set_questions([practice.id])
        exam = Exam.create(teacher, "Midterm", 60, opens_at=NOW - timedelta(hours=1),
                           closes_at=NOW + timedelta(hours=3), status="published")
        Question.create(exam.id, teacher, "Add", "Print a + b.", position=1, points=10)
        session = ExamSession.create(exam.id, student, NOW - timedelta(minutes=5),
                                     NOW + timedelta(minutes=55))
    return {"practice": practice.id, "set": practice_set.id, "homework": homework.id,
            "session": session.id}


def page(client, url):
    response = client.get(url)
    assert response.status_code == 200
    return response.get_data(as_text=True)


@pytest.mark.parametrize("which", ["practice", "set", "homework"])
def test_practice_and_homework_pages_have_the_hint_panel(client, login, world, which):
    login(STUDENT)
    url = {"practice": f"/practice/{world['practice']}",
           "set": f"/practice/sets/{world['set']}",
           "homework": f"/homework/{world['homework']}"}[which]
    html = page(client, url)
    assert 'id="aiHintPanel"' in html
    assert 'id="aiHintAsk"' in html
    assert 'id="aiHintMessage"' in html
    assert "ai_hint.js" in html
    assert "ai_hint.css" in html
    assert "never give the full solution" in html
    assert 'id="aiHintConsent"' in html
    assert "I consent to sending this attempt" in html


def test_exam_page_has_no_hint_panel_or_script(client, login, world):
    login(STUDENT)
    for url in (f"/student/sessions/{world['session']}/workspace", "/student/exam-workspace"):
        html = page(client, url)
        for marker in AI_MARKERS:
            assert marker not in html, f"{marker} found on {url}"


def test_exam_scripts_never_call_the_ai_route(client):
    for script in ("exam_workspace.js", "exam_workspace_gui.js", "editor.js",
                   "python_console.js"):
        js = client.get(f"/static/js/{script}").get_data(as_text=True)
        assert "/api/ai/" not in js, script


def test_workspace_only_shares_hint_context_outside_exams(client):
    js = client.get("/static/js/exam_workspace.js").get_data(as_text=True)
    start = js.index("function exposeHintContext()")
    assert "if (!UNTIMED_MODE) return;" in js[start:start + 200]


def test_hint_script_posts_to_the_route_and_shows_text_safely(client):
    js = client.get("/static/js/ai_hint.js").get_data(as_text=True)
    assert '"/api/ai/hint"' in js
    assert "X-CSRFToken" in js
    assert "Retry-After" in js
    assert "Your code has changed since this hint." in js
    assert "ai_transfer_consent" in js
    assert "consentBox.checked" in js
    assert "innerHTML" not in js            # hints are only ever set with textContent
    assert "textContent = item.hint" in js

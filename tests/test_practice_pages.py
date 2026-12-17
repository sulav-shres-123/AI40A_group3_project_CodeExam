"""Practice pages are student-only and load their data through the practice API (US-30)."""
from datetime import datetime

from app.models.exam import Exam
from app.models.practice_attempt import PracticeAttempt
from app.models.question import Question
from tests.conftest import STUDENT, TEACHER


def test_practice_bank_page_renders_for_students(client, login):
    login(STUDENT)
    response = client.get("/practice")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "Practice bank" in page
    assert 'id="topicFilter"' in page
    assert 'id="difficultyFilter"' in page
    assert 'id="clearFilters"' in page
    assert 'id="practiceList"' in page
    assert "practice_bank.js" in page
    assert 'href="/practice"' in page


def test_practice_bank_page_is_students_only(client, login):
    response = client.get("/practice")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]
    login(TEACHER)
    assert client.get("/practice").status_code == 403


def test_practice_bank_js_uses_filters_and_clear(client):
    js = client.get("/static/js/practice_bank.js").get_data(as_text=True)
    assert "/api/practice/questions" in js
    assert "topicFilter" in js
    assert "difficultyFilter" in js
    assert "clearFilters" in js
    assert "No practice questions match these filters." in js
    assert "textContent" in js


def test_practice_history_page_renders_for_students(client, login):
    login(STUDENT)
    response = client.get("/practice/history")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "Practice history" in page
    assert 'id="summaryAttempts"' in page
    assert 'id="summaryRate"' in page
    assert 'id="historyRows"' in page
    assert "practice_history.js" in page
    assert 'href="/practice/history"' in page


def test_practice_history_page_is_students_only(client, login):
    response = client.get("/practice/history")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]
    login(TEACHER)
    assert client.get("/practice/history").status_code == 403


def test_practice_history_js_uses_the_history_api(client):
    js = client.get("/static/js/practice_history.js").get_data(as_text=True)
    assert "/api/practice/history" in js
    assert "pass_rate" in js
    assert "question_title" in js
    assert "textContent" in js


def test_dashboard_counts_distinct_fully_passed_practice_questions(
        app, client, login, user_id):
    with app.app_context():
        solved = Question.create(exam_id=None, author_id=None, title="Solved",
                                 statement="Pass this one.", position=1)
        partial = Question.create(exam_id=None, author_id=None, title="Partial",
                                  statement="Keep trying.", position=2)
        student_id = user_id(STUDENT)
        PracticeAttempt.create(student_id, solved.id, "pass", "completed", 2, 2,
                               attempted_at=datetime(2026, 12, 15, 9, 0))
        PracticeAttempt.create(student_id, solved.id, "pass-again", "completed", 2, 2,
                               attempted_at=datetime(2026, 12, 15, 10, 0))
        PracticeAttempt.create(student_id, partial.id, "partial", "completed", 1, 2,
                               attempted_at=datetime(2026, 12, 15, 11, 0))

    login(STUDENT)
    body = client.get("/api/student/overview").get_json()
    assert body["practice"] == {"solved": 1, "total": 2}


def test_practice_attempt_page_renders_untimed_editor(app, client, login):
    with app.app_context():
        question = Question.create(
            exam_id=None, author_id=None, title="Add Two Numbers",
            statement="Print the sum.", starter_code="print(1)\n", position=1)

    login(STUDENT)
    response = client.get(f"/practice/{question.id}")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert f'data-question-id="{question.id}"' in page
    assert 'id="editor"' in page
    assert 'id="runCode"' in page
    assert 'id="submitAttempt"' in page
    assert "practice_attempt.js" in page
    assert "No timer" in page
    assert "examTimer" not in page
    assert "/api/sessions" not in page


def test_practice_attempt_page_rejects_missing_and_exam_questions(app, client, login,
                                                                   user_id):
    with app.app_context():
        exam = Exam.create(user_id(TEACHER), "Midterm", 60)
        exam_question = Question.create(
            exam_id=exam.id, author_id=user_id(TEACHER), title="Exam Question",
            statement="Not practice", position=1)

    login(STUDENT)
    assert client.get("/practice/999999").status_code == 404
    assert client.get(f"/practice/{exam_question.id}").status_code == 404


def test_practice_attempt_page_is_students_only(app, client, login):
    with app.app_context():
        question = Question.create(
            exam_id=None, author_id=None, title="Add Two Numbers",
            statement="Print the sum.", position=1)

    response = client.get(f"/practice/{question.id}")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]
    login(TEACHER)
    assert client.get(f"/practice/{question.id}").status_code == 403


def test_practice_attempt_js_uses_practice_apis_only(client):
    js = client.get("/static/js/practice_attempt.js").get_data(as_text=True)
    assert "/api/practice/questions/" in js
    assert "/attempts" in js
    assert "/api/student/run" in js
    assert "/api/sessions" not in js
    assert "integrity" not in js.lower()
    assert "setInterval" not in js
    assert "textContent" in js


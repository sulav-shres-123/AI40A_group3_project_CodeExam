"""Practice pages are student-only and load their data through the practice API (US-30)."""
from datetime import datetime

from app.models.exam import Exam
from app.models.practice_attempt import PracticeAttempt
from app.models.question import Question
from app.models.school_class import SchoolClass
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


def test_practice_attempt_page_allows_closed_assigned_exam_questions(
        app, client, login, user_id):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        student_id = user_id(STUDENT)
        class_a = SchoolClass.create("CS200", "A", teacher_id)
        class_a.add_student(student_id)
        closed_exam = Exam.create(teacher_id, "Closed exam", 60, status="closed")
        closed_exam.set_classes([class_a.id])
        reused = Question.create(
            exam_id=closed_exam.id, author_id=teacher_id, title="Closed Question",
            statement="Reuse this.", position=1)
        draft_exam = Exam.create(teacher_id, "Draft exam", 60, status="draft")
        draft_exam.set_classes([class_a.id])
        draft = Question.create(
            exam_id=draft_exam.id, author_id=teacher_id, title="Draft Question",
            statement="Not yet.", position=1)

    login(STUDENT)
    assert client.get(f"/practice/{reused.id}").status_code == 200
    assert client.get(f"/practice/{draft.id}").status_code == 404


def test_dashboard_practice_total_includes_closed_assigned_questions(
        app, client, login, user_id):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        student_id = user_id(STUDENT)
        Question.create(exam_id=None, author_id=None, title="Bank",
                        statement="Practice.", position=1)
        class_a = SchoolClass.create("CS200", "A", teacher_id)
        class_a.add_student(student_id)
        exam = Exam.create(teacher_id, "Closed exam", 60, status="closed")
        exam.set_classes([class_a.id])
        Question.create(exam_id=exam.id, author_id=teacher_id, title="Closed",
                        statement="Reuse.", position=1)

    login(STUDENT)
    body = client.get("/api/student/overview").get_json()
    assert body["practice"] == {"solved": 0, "total": 2}


def test_practice_attempt_page_renders_untimed_editor(app, client, login):
    with app.app_context():
        question = Question.create(
            exam_id=None, author_id=None, title="Add Two Numbers",
            statement="Print the sum.", starter_code="print(1)\n", position=1)

    login(STUDENT)
    response = client.get(f"/practice/{question.id}")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert 'data-mode="practice"' in page
    assert f'data-question-id="{question.id}"' in page
    assert 'id="editor"' in page
    assert 'id="runCode"' in page
    assert 'id="submitAttempt"' in page
    assert "exam_workspace.js" in page
    assert "exam_workspace.css" in page
    assert "python_console.js" in page
    assert "data-python-worker=" in page
    assert response.headers["Cross-Origin-Opener-Policy"] == "same-origin"
    assert response.headers["Cross-Origin-Embedder-Policy"] == "require-corp"
    assert "No timer" in page
    assert "practice_attempt.js" not in page
    assert "examTimer" not in page
    assert "Proctor active" not in page
    assert "Submit Exam" not in page
    assert "flagReview" not in page
    assert 'id="autosave"' not in page
    assert "Reverse Singly Linked List" not in page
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


def test_practice_workspace_js_uses_practice_apis_only(client):
    js = client.get("/static/js/exam_workspace.js").get_data(as_text=True)
    assert 'dataset.mode === "practice"' in js
    assert "/api/practice/questions/" in js
    assert "/attempts" in js
    assert "/api/student/run" in js
    boot = js.split("async function bootPractice()", 1)[1].split(
        "function failPractice", 1)[0]
    assert "/api/sessions" not in boot
    assert "startAutosave" not in boot
    assert "startSessionTimer" not in boot
    submit = js.split("async function onSubmitAttempt()", 1)[1].split(
        "// ── Event: Submit solution", 1)[0]
    assert "/api/practice/questions/" in submit
    assert "/api/sessions" not in submit
    assert "textContent" in js


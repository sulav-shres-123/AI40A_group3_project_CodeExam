"""#25: the teacher's Question Bank lists exam and practice questions, opens each row to a
preview, and copies a question (with its tests) into an exam nobody has started."""
from datetime import datetime, timedelta

from app.database import get_db
from app.models.test_case import TestCase as Case
from app.models.user import User
from tests.conftest import STUDENT, TEACHER

OTHER = {"name": "Other Teacher", "email": "other@test.local", "password": "other-pass-1"}


def _exam(client, title):
    response = client.post("/api/exams", json={"title": title, "duration_minutes": 60})
    assert response.status_code == 201
    return response.get_json()["id"]


def _question(client, exam_id, title):
    response = client.post(f"/api/exams/{exam_id}/questions",
                           json={"title": title, "statement": "Print a + b.", "points": 7})
    assert response.status_code == 201
    question = response.get_json()
    for stdin, expected, hidden in (("1 2", "3", False), ("5 5", "10", True)):
        assert client.post(f"/api/questions/{question['id']}/tests",
                           json={"stdin": stdin, "expected_stdout": expected,
                                 "is_hidden": hidden}).status_code == 201
    return question


def _practice(client, title):
    response = client.post("/api/teacher/practice/questions", json={
        "title": title, "statement": "Print the input reversed.", "points": 5,
        "tests": [{"stdin": "abc", "expected_stdout": "cba", "is_hidden": False}]})
    assert response.status_code == 201
    return response.get_json()


def _start(app, exam_id, student_id):
    started = datetime(2026, 12, 10, 9, 5)
    with app.app_context():
        db = get_db()
        with db.transaction():
            db.execute("INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at)"
                       " VALUES (%s, %s, %s, %s)",
                       (exam_id, student_id, started, started + timedelta(minutes=60)))


def test_bank_lists_practice_questions_with_a_preview_and_copy_targets(
        app, client, login, user_id):
    login(TEACHER)
    first = _exam(client, "Midterm")
    started = _exam(client, "Started exam")
    _question(client, first, "Add two numbers")
    _question(client, started, "Started question")
    _practice(client, "Reverse a string")
    _start(app, started, user_id(STUDENT))

    page = client.get("/teacher/question-bank").get_data(as_text=True)
    assert "Reverse a string" in page and "Practice question" in page
    assert "Print a + b." in page              # the preview shows the statement
    assert "<code>1 2</code>" in page          # and the sample test
    assert "<code>5 5</code>" not in page      # but not the hidden one
    assert f"/teacher/dashboard?edit={first}" in page
    assert f'<option value="{first}">Midterm</option>' in page
    assert f'<option value="{started}">' not in page   # started exams can't take copies


def test_copy_question_into_exam_brings_its_tests(app, client, login):
    login(TEACHER)
    source_exam = _exam(client, "Source")
    target = _exam(client, "Target")
    source = _question(client, source_exam, "Add two numbers")
    practice = _practice(client, "Reverse a string")

    response = client.post(f"/api/exams/{target}/questions/copy", json={"question_id": source["id"]})
    assert response.status_code == 201
    copied = response.get_json()
    assert copied["exam_id"] == target and copied["position"] == 1
    assert copied["title"] == "Add two numbers" and copied["points"] == 7.0
    assert [(t["stdin"], t["is_hidden"]) for t in copied["tests"]] == [("1 2", False), ("5 5", True)]

    second = client.post(f"/api/exams/{target}/questions/copy",
                         json={"question_id": practice["id"]}).get_json()
    assert second["position"] == 2
    with app.app_context():
        assert len(Case.all_for_question(source["id"])) == 2   # the original is untouched
        assert len(Case.all_for_question(second["id"])) == 1


def test_copy_is_refused_for_started_exams_and_other_teachers(app, client, login, user_id):
    login(TEACHER)
    source_exam = _exam(client, "Source")
    target = _exam(client, "Target")
    source = _question(client, source_exam, "Add two numbers")
    assert client.post(f"/api/exams/{target}/questions/copy",
                       json={"question_id": "x"}).status_code == 400
    assert client.post(f"/api/exams/{target}/questions/copy",
                       json={"question_id": 99999}).status_code == 404

    with app.app_context():
        User.create(OTHER["name"], OTHER["email"], OTHER["password"], "teacher")
    login(OTHER)
    own = _exam(client, "Other's exam")
    assert client.post(f"/api/exams/{own}/questions/copy",
                       json={"question_id": source["id"]}).status_code == 403
    assert client.post(f"/api/exams/{target}/questions/copy",
                       json={"question_id": source["id"]}).status_code == 403

    login(TEACHER)
    _start(app, target, user_id(STUDENT))
    refused = client.post(f"/api/exams/{target}/questions/copy", json={"question_id": source["id"]})
    assert refused.status_code == 409
    login(STUDENT)
    assert client.post(f"/api/exams/{target}/questions/copy",
                       json={"question_id": source["id"]}).status_code == 403

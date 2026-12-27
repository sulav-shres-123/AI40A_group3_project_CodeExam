"""US-04: once a student has started an exam, its questions and tests are locked.

Deleting a question then would erase students' submissions with it (ON DELETE CASCADE),
and changing points, limits or tests would grade students on different terms. Text
(title, statement, starter code) stays editable so a teacher can still fix a typo.
"""
from datetime import datetime, timedelta

import pytest

from app.database import get_db
from tests.conftest import STUDENT, TEACHER

STARTED = "Students have started this exam. Archive it instead."
QUESTION_LOCKED = "Students have started this exam, so its questions can no longer be removed."
ADD_LOCKED = "Students have started this exam, so questions can no longer be added."
FIELD_LOCKED = "Students have started this exam; this field can no longer change."


def _exam(client):
    response = client.post("/api/exams", json={"title": "Locked Exam", "duration_minutes": 60})
    assert response.status_code == 201
    return response.get_json()["id"]


def _question(client, exam_id, title="Add two numbers", **overrides):
    response = client.post(f"/api/exams/{exam_id}/questions",
                           json={"title": title, "statement": "Print a + b.", "points": 10,
                                 **overrides})
    assert response.status_code == 201
    return response.get_json()


def _test_case(client, question_id, hidden=True):
    response = client.post(f"/api/questions/{question_id}/tests",
                           json={"stdin": "1 2", "expected_stdout": "3", "is_hidden": hidden})
    assert response.status_code == 201
    return response.get_json()


def _start(app, exam_id, student_id):
    """A student session inserted directly, as POST /api/exams/<id>/start would."""
    started = datetime(2026, 12, 10, 9, 5)
    with app.app_context():
        db = get_db()
        with db.transaction():
            return db.execute(
                "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at)"
                " VALUES (%s, %s, %s, %s)",
                (exam_id, student_id, started, started + timedelta(minutes=60)))


def _graded_submission(app, session_id, question_id):
    with app.app_context():
        db = get_db()
        with db.transaction():
            return db.execute(
                "INSERT INTO submissions (session_id, question_id, code, submitted_at, status,"
                " auto_score, tests_passed, tests_total)"
                " VALUES (%s, %s, 'print(3)', %s, 'graded', 10, 1, 1)",
                (session_id, question_id, datetime(2026, 12, 10, 9, 30)))


def _count(app, sql, params):
    with app.app_context():
        return get_db().fetch_one(sql, params)["n"]


@pytest.fixture
def started_exam(client, app, login, user_id):
    """A teacher's exam with one question and one hidden test, started by a student."""
    login(TEACHER)
    exam_id = _exam(client)
    question = _question(client, exam_id)
    test = _test_case(client, question["id"])
    session_id = _start(app, exam_id, user_id(STUDENT))
    return {"exam_id": exam_id, "question": question, "test": test, "session_id": session_id}


# ---------------------------------------------------------------- the data-loss bug
def test_deleting_a_question_after_a_start_is_409_and_keeps_the_grades(client, app,
                                                                        started_exam):
    question_id = started_exam["question"]["id"]
    submission_id = _graded_submission(app, started_exam["session_id"], question_id)

    response = client.delete(f"/api/questions/{question_id}")

    assert response.status_code == 409
    assert response.get_json()["message"] == QUESTION_LOCKED
    assert _count(app, "SELECT COUNT(*) AS n FROM questions WHERE id = %s", (question_id,)) == 1
    assert _count(app, "SELECT COUNT(*) AS n FROM submissions WHERE id = %s",
                  (submission_id,)) == 1


def test_adding_a_question_after_a_start_is_409(client, app, started_exam):
    response = client.post(f"/api/exams/{started_exam['exam_id']}/questions",
                           json={"title": "Late question", "statement": "x", "points": 5})
    assert response.status_code == 409
    assert response.get_json()["message"] == ADD_LOCKED
    assert _count(app, "SELECT COUNT(*) AS n FROM questions WHERE exam_id = %s",
                  (started_exam["exam_id"],)) == 1


@pytest.mark.parametrize("field,value", [
    ("points", 20), ("cpu_limit", 3), ("memory_limit", 65536), ("position", 2),
])
def test_grading_fields_lock_after_a_start(client, started_exam, field, value):
    question = started_exam["question"]
    response = client.patch(f"/api/questions/{question['id']}", json={field: value})
    assert response.status_code == 409
    assert response.get_json()["fields"][field] == FIELD_LOCKED


def test_text_can_still_be_fixed_after_a_start(client, started_exam):
    question = started_exam["question"]
    response = client.patch(f"/api/questions/{question['id']}",
                            json={"title": "Add two integers", "statement": "Print a + b (fixed)."})
    assert response.status_code == 200
    assert response.get_json()["statement"] == "Print a + b (fixed)."


def test_dashboard_save_with_unchanged_numbers_is_allowed_after_a_start(client, started_exam):
    """The teacher dashboard sends every field on save; unchanged numbers are not edits."""
    question = started_exam["question"]
    response = client.patch(f"/api/questions/{question['id']}", json={
        "title": question["title"], "statement": "Typo fixed.", "starter_code": "",
        "points": question["points"], "cpu_limit": question["cpu_limit"],
        "memory_limit": question["memory_limit"]})
    assert response.status_code == 200
    assert response.get_json()["statement"] == "Typo fixed."


# ---------------------------------------------------------------- test cases
def test_adding_a_test_after_a_start_is_409(client, app, started_exam):
    question_id = started_exam["question"]["id"]
    response = client.post(f"/api/questions/{question_id}/tests",
                           json={"stdin": "5 5", "expected_stdout": "10"})
    assert response.status_code == 409
    assert _count(app, "SELECT COUNT(*) AS n FROM test_cases WHERE question_id = %s",
                  (question_id,)) == 1


def test_changing_a_test_after_a_start_is_409(client, started_exam):
    test = started_exam["test"]
    response = client.patch(f"/api/tests/{test['id']}", json={"expected_stdout": "4"})
    assert response.status_code == 409
    tests = client.get(f"/api/questions/{started_exam['question']['id']}/tests").get_json()
    assert tests[0]["expected_stdout"] == "3"


def test_resending_an_unchanged_test_after_a_start_is_allowed(client, started_exam):
    test = started_exam["test"]
    response = client.patch(f"/api/tests/{test['id']}", json={
        "stdin": test["stdin"], "expected_stdout": test["expected_stdout"],
        "is_hidden": test["is_hidden"]})
    assert response.status_code == 200


def test_deleting_a_test_after_a_start_is_409(client, app, started_exam):
    test = started_exam["test"]
    assert client.delete(f"/api/tests/{test['id']}").status_code == 409
    assert _count(app, "SELECT COUNT(*) AS n FROM test_cases WHERE id = %s", (test["id"],)) == 1


# ---------------------------------------------------------------- ownership still comes first
def test_another_teacher_gets_403_not_409(client, app, login, started_exam):
    from app.models.user import User
    with app.app_context():
        User.create("Other Teacher", "other-lock@test.local", "other-pass-1", "teacher")
    login({"name": "Other Teacher", "email": "other-lock@test.local", "password": "other-pass-1"})
    assert client.delete(f"/api/questions/{started_exam['question']['id']}").status_code == 403


# ---------------------------------------------------------------- before any start
def test_before_a_start_delete_works_and_renumbers_without_gaps(client, login):
    login(TEACHER)
    exam_id = _exam(client)
    first = _question(client, exam_id, "First")
    second = _question(client, exam_id, "Second")
    third = _question(client, exam_id, "Third")

    assert client.delete(f"/api/questions/{second['id']}").status_code == 204

    questions = client.get(f"/api/exams/{exam_id}").get_json()["questions"]
    assert [(q["id"], q["position"]) for q in questions] == [(first["id"], 1), (third["id"], 2)]


def test_before_a_start_tests_can_still_change(client, login):
    login(TEACHER)
    question = _question(client, _exam(client))
    test = _test_case(client, question["id"])
    assert client.patch(f"/api/tests/{test['id']}", json={"expected_stdout": "4"}).status_code == 200
    assert client.delete(f"/api/tests/{test['id']}").status_code == 204


# ---------------------------------------------------------------- whole-number points
@pytest.mark.parametrize("points", [1.5, "2.5", 0.1])
def test_points_must_be_a_whole_number_on_create(client, login, points):
    login(TEACHER)
    response = client.post(f"/api/exams/{_exam(client)}/questions",
                           json={"title": "x", "statement": "y", "points": points})
    assert response.status_code == 400
    assert "points" in response.get_json()["fields"]


def test_points_must_be_a_whole_number_on_edit(client, login):
    login(TEACHER)
    question = _question(client, _exam(client))
    response = client.patch(f"/api/questions/{question['id']}", json={"points": 1.5})
    assert response.status_code == 400
    assert "points" in response.get_json()["fields"]


def test_whole_points_written_as_10_0_are_accepted(client, login):
    login(TEACHER)
    question = _question(client, _exam(client), points=10.0)
    assert question["points"] == 10.0

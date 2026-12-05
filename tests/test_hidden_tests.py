"""US-06: hidden test cases (teachers see them, students only get a count)."""
import json
from datetime import datetime

from app.models.exam import Exam
from app.models.question import Question
from app.models.school_class import SchoolClass
from app.models.test_case import TestCase
from app.models.user import User
from tests.conftest import STUDENT, TEACHER

VISIBLE = {"stdin": "sample-in", "expected_stdout": "sample-out", "is_hidden": False}
HIDDEN = {"stdin": "SECRET_INPUT_123", "expected_stdout": "SECRET_OUTPUT_456",
          "is_hidden": True}
OPENS = datetime(2026, 12, 10, 9, 0)
CLOSES = datetime(2026, 12, 10, 11, 0)


def _publishable_exam(teacher_id, title="US-06 Exam"):
    """A draft that already has a class and a window, so only the question rules remain."""
    exam = Exam.create(teacher_id, title, 60, opens_at=OPENS, closes_at=CLOSES)
    school_class = SchoolClass.create("CS200", "A", teacher_id)
    exam.set_classes([school_class.id])
    return exam


def _exam_and_question(client):
    exam = client.post("/api/exams", json={"title": "US-06 Exam",
                                           "duration_minutes": 60}).get_json()
    question = client.post(f"/api/exams/{exam['id']}/questions", json={
        "title": "Reverse a string",
        "statement": "Return the input reversed.",
        "points": 10,
    }).get_json()
    return exam["id"], question["id"]


def test_teacher_sees_visible_and_hidden_tests(client, login):
    login(TEACHER)
    _, question_id = _exam_and_question(client)
    client.post(f"/api/questions/{question_id}/tests", json=VISIBLE)
    client.post(f"/api/questions/{question_id}/tests", json=HIDDEN)

    response = client.get(f"/api/questions/{question_id}/tests")
    assert response.status_code == 200
    tests = response.get_json()
    assert [test["is_hidden"] for test in tests] == [False, True]
    assert tests[0]["stdin"] == VISIBLE["stdin"]
    assert tests[1]["stdin"] == HIDDEN["stdin"]


def test_students_cannot_list_tests(client, login):
    login(TEACHER)
    _, question_id = _exam_and_question(client)
    login(STUDENT)
    assert client.get(f"/api/questions/{question_id}/tests").status_code == 403


def test_visitors_are_refused(client, login):
    login(TEACHER)
    _, question_id = _exam_and_question(client)
    client.post("/logout")
    assert client.get(f"/api/questions/{question_id}/tests").status_code == 401


def test_another_teacher_cannot_list_tests(app, client, login):
    login(TEACHER)
    _, question_id = _exam_and_question(client)
    with app.app_context():
        User.create("Other Teacher", "other@test.local", "other-pass-1", "teacher")
    login({"email": "other@test.local", "password": "other-pass-1"})
    assert client.get(f"/api/questions/{question_id}/tests").status_code == 403


def test_missing_question_is_404(client, login):
    login(TEACHER)
    assert client.get("/api/questions/999999/tests").status_code == 404


def test_to_student_dict_hides_hidden_tests(app, user_id):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        exam = Exam.create(teacher_id, "US-06 Exam", 60)
        question = Question.create(exam.id, teacher_id, "Reverse", "Return reversed.", points=10)
        visible = TestCase.create(question.id, VISIBLE["stdin"], VISIBLE["expected_stdout"])
        TestCase.create(question.id, HIDDEN["stdin"], HIDDEN["expected_stdout"], is_hidden=True)

        student_view = Question.find_by_id(question.id).to_student_dict()

    assert student_view["hidden_test_count"] == 1
    assert len(student_view["sample_tests"]) == 1
    assert student_view["sample_tests"][0]["id"] == visible.id
    assert student_view["sample_tests"][0]["expected_output"] == VISIBLE["expected_stdout"]
    for field in ("cpu_limit", "memory_limit", "author_id"):
        assert field not in student_view

    serialised = json.dumps(student_view)
    assert HIDDEN["stdin"] not in serialised
    assert HIDDEN["expected_stdout"] not in serialised


def test_publish_problems_reports_no_questions(app, user_id):
    with app.app_context():
        exam = _publishable_exam(user_id(TEACHER), "Empty exam")
        assert Exam.find_by_id(exam.id).publish_problems() == ["The exam has no questions."]


def test_publish_problems_names_a_question_without_a_hidden_test(app, user_id):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        exam = _publishable_exam(teacher_id)
        first = Question.create(exam.id, teacher_id, "One", "First question.", points=5)
        second = Question.create(exam.id, teacher_id, "Two", "Second question.", points=5)
        TestCase.create(first.id, "a", "b", is_hidden=True)
        TestCase.create(second.id, "c", "d")          # visible only

        assert Exam.find_by_id(exam.id).publish_problems() == ["Question 2 has no hidden test."]


def test_publish_problems_is_empty_when_every_question_has_a_hidden_test(app, user_id):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        exam = _publishable_exam(teacher_id)
        for position in (1, 2):
            question = Question.create(exam.id, teacher_id, f"Question {position}",
                                       "Statement.", points=5)
            TestCase.create(question.id, "in", "out", is_hidden=True)

        assert Exam.find_by_id(exam.id).publish_problems() == []

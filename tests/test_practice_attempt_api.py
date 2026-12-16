"""Practice attempt API tests (US-30). Judge0 is faked, so no Docker is needed."""
from app.controllers.api import practice_api
from app.models.exam import Exam
from app.models.practice_attempt import PracticeAttempt
from app.models.question import Question
from app.models.submission import Submission
from app.models.test_case import TestCase as Case
from app.services.judge0_client import Judge0Error, Judge0Unavailable
from app.services.sandbox import ACCEPTED, INTERNAL_ERROR, WRONG_ANSWER, TestRunResult
from tests.conftest import STUDENT, TEACHER


def _practice_with_tests(app, user_id, hidden=False):
    with app.app_context():
        question = Question.create(exam_id=None, author_id=None, title="Add Two Numbers",
                                   statement="Print the sum.", position=1, topic="Arrays",
                                   difficulty="Easy")
        Case.create(question.id, "2 3\n", "5\n", is_hidden=False)
        if hidden:
            Case.create(question.id, "4 5\n", "9\n", is_hidden=True)
        return question.id


def _results(tests, statuses):
    return [
        TestRunResult(test.id, status, f"out-{position}", "", 10, 1000, f"tok-{position}")
        for position, (test, status) in enumerate(zip(tests, statuses), start=1)
    ]


def test_attempt_requires_a_student(client):
    assert client.post("/api/practice/questions/1/attempts",
                       json={"code": "print(1)"}).status_code == 401


def test_teachers_cannot_submit_practice_attempts(client, login):
    login(TEACHER)
    assert client.post("/api/practice/questions/1/attempts",
                       json={"code": "print(1)"}).status_code == 403


def test_attempt_rejects_missing_or_exam_questions(app, client, login, user_id):
    with app.app_context():
        exam = Exam.create(user_id(TEACHER), "Midterm", 60)
        exam_question = Question.create(
            exam_id=exam.id, author_id=user_id(TEACHER), title="Exam Question",
            statement="Not practice", position=1)

    login(STUDENT)
    assert client.post("/api/practice/questions/999999/attempts",
                       json={"code": "print(1)"}).status_code == 404
    assert client.post(f"/api/practice/questions/{exam_question.id}/attempts",
                       json={"code": "print(1)"}).status_code == 404


def test_empty_code_is_rejected_without_running(app, client, login, user_id, monkeypatch):
    question_id = _practice_with_tests(app, user_id)
    called = {"n": 0}

    def fake_grade(*args, **kwargs):
        called["n"] += 1
        return [], []

    monkeypatch.setattr(practice_api.practice, "grade", fake_grade)
    login(STUDENT)
    response = client.post(f"/api/practice/questions/{question_id}/attempts",
                           json={"code": "   "})
    assert response.status_code == 400
    assert called["n"] == 0


def test_question_without_tests_saves_nothing(app, client, login, user_id, monkeypatch):
    with app.app_context():
        question = Question.create(exam_id=None, author_id=None, title="No Tests",
                                   statement="Nothing to run.", position=1)
    login(STUDENT)
    response = client.post(f"/api/practice/questions/{question.id}/attempts",
                           json={"code": "print(1)"})
    assert response.status_code == 400
    with app.app_context():
        assert PracticeAttempt.list_for_student(user_id(STUDENT)) == []


def test_attempt_saves_counts_and_hides_hidden_output(app, client, login, user_id, monkeypatch):
    question_id = _practice_with_tests(app, user_id, hidden=True)

    def fake_grade(question, code):
        tests = Case.all_for_question(question.id)
        return tests, _results(tests, [ACCEPTED, WRONG_ANSWER])

    monkeypatch.setattr(practice_api.practice, "grade", fake_grade)
    login(STUDENT)
    response = client.post(f"/api/practice/questions/{question_id}/attempts",
                           json={"code": "print(5)"})
    assert response.status_code == 201
    body = response.get_json()
    assert body["attempt"]["status"] == "completed"
    assert body["attempt"]["tests_passed"] == 1
    assert body["attempt"]["tests_total"] == 2
    assert [row["status"] for row in body["results"]] == [ACCEPTED, WRONG_ANSWER]
    assert body["results"][0]["stdout"] == "out-1"
    assert body["results"][1]["is_hidden"] is True
    assert "stdout" not in body["results"][1]
    assert "out-2" not in response.get_data(as_text=True)

    with app.app_context():
        attempts = PracticeAttempt.list_for_student(user_id(STUDENT))
        assert len(attempts) == 1
        assert attempts[0].question_id == question_id
        assert attempts[0].code == "print(5)"
        assert Submission.db().fetch_one("SELECT COUNT(*) AS n FROM submissions")["n"] == 0


def test_all_accepted_is_a_completed_attempt(app, client, login, user_id, monkeypatch):
    question_id = _practice_with_tests(app, user_id)

    def fake_grade(question, code):
        tests = Case.all_for_question(question.id)
        return tests, _results(tests, [ACCEPTED])

    monkeypatch.setattr(practice_api.practice, "grade", fake_grade)
    login(STUDENT)
    body = client.post(f"/api/practice/questions/{question_id}/attempts",
                       json={"code": "print(5)"}).get_json()
    assert body["attempt"]["tests_passed"] == 1
    assert body["attempt"]["tests_total"] == 1


def test_sandbox_down_saves_nothing(app, client, login, user_id, monkeypatch):
    question_id = _practice_with_tests(app, user_id)

    def fake_grade(*args, **kwargs):
        raise Judge0Unavailable("down")

    monkeypatch.setattr(practice_api.practice, "grade", fake_grade)
    login(STUDENT)
    response = client.post(f"/api/practice/questions/{question_id}/attempts",
                           json={"code": "print(5)"})
    assert response.status_code == 503
    with app.app_context():
        assert PracticeAttempt.list_for_student(user_id(STUDENT)) == []


def test_judge0_config_error_saves_nothing(app, client, login, user_id, monkeypatch):
    question_id = _practice_with_tests(app, user_id)

    def fake_grade(*args, **kwargs):
        raise Judge0Error("Check JUDGE0_AUTH_TOKEN")

    monkeypatch.setattr(practice_api.practice, "grade", fake_grade)
    login(STUDENT)
    response = client.post(f"/api/practice/questions/{question_id}/attempts",
                           json={"code": "print(5)"})
    assert response.status_code == 502
    assert "JUDGE0_AUTH_TOKEN" in response.get_json()["message"]
    with app.app_context():
        assert PracticeAttempt.list_for_student(user_id(STUDENT)) == []


def test_internal_error_is_saved_as_an_error_attempt(app, client, login, user_id, monkeypatch):
    question_id = _practice_with_tests(app, user_id)

    def fake_grade(question, code):
        tests = Case.all_for_question(question.id)
        return tests, _results(tests, [INTERNAL_ERROR])

    monkeypatch.setattr(practice_api.practice, "grade", fake_grade)
    login(STUDENT)
    response = client.post(f"/api/practice/questions/{question_id}/attempts",
                           json={"code": "print(5)"})
    assert response.status_code == 502
    with app.app_context():
        attempts = PracticeAttempt.list_for_student(user_id(STUDENT))
        assert len(attempts) == 1
        assert attempts[0].status == "error"
        assert attempts[0].tests_passed is None
        assert attempts[0].tests_total == 1

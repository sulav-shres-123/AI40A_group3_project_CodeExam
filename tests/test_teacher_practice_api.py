"""Teacher authoring for exam-less practice questions (US-30)."""
from app.models.question import Question
from app.models.test_case import TestCase as Case
from app.models.user import User
from tests.conftest import STUDENT, TEACHER


def _payload(**overrides):
    body = {
        "title": "Reverse a string",
        "topic": "Strings",
        "difficulty": "Easy",
        "points": 15,
        "statement": "Print the input reversed.",
        "starter_code": "def solve():\n    pass\n",
        "tests": [
            {"stdin": "abc\n", "expected_stdout": "cba\n", "is_hidden": False},
            {"stdin": "ab\n", "expected_stdout": "ba\n", "is_hidden": True},
        ],
    }
    body.update(overrides)
    return body


def test_teacher_practice_authoring_requires_a_teacher(client):
    assert client.get("/api/teacher/practice/questions").status_code == 401
    assert client.post("/api/teacher/practice/questions", json=_payload()).status_code == 401


def test_students_cannot_author_practice_questions(client, login):
    login(STUDENT)
    assert client.get("/api/teacher/practice/questions").status_code == 403
    assert client.post("/api/teacher/practice/questions", json=_payload()).status_code == 403


def test_teacher_creates_an_examless_practice_question_with_tests(
        app, client, login, user_id):
    login(TEACHER)
    response = client.post("/api/teacher/practice/questions", json=_payload())
    assert response.status_code == 201
    body = response.get_json()
    assert body["exam_id"] is None
    assert body["author_id"] == user_id(TEACHER)
    assert body["source"] == "teacher"
    assert body["topic"] == "Strings"
    assert body["difficulty"] == "Easy"
    assert body["points"] == 15.0
    assert [test["is_hidden"] for test in body["tests"]] == [False, True]

    with app.app_context():
        question = Question.find_by_id(body["id"])
        assert question.exam_id is None
        tests = Case.all_for_question(question.id)
        assert len(tests) == 2
        assert tests[0].stdin == "abc\n"
        assert tests[1].is_hidden is True

    listed = client.get("/api/teacher/practice/questions").get_json()["questions"]
    assert [q["id"] for q in listed] == [body["id"]]
    assert len(listed[0]["tests"]) == 2

    login(STUDENT)
    bank = client.get("/api/practice/questions").get_json()["questions"]
    assert [q["id"] for q in bank] == [body["id"]]


def test_practice_authoring_validates_question_and_tests(app, client, login):
    login(TEACHER)
    cases = [
        (_payload(title=""), "title"),
        (_payload(statement=""), "statement"),
        (_payload(difficulty="Impossible"), "difficulty"),
        (_payload(topic="x" * 121), "topic"),
        (_payload(tests=[]), "tests"),
        (_payload(tests=[{"stdin": "", "expected_stdout": ""}]), "tests.0.stdin"),
        (_payload(tests=[{"stdin": "1", "expected_stdout": "1", "is_hidden": "yes"}]),
         "tests.0.is_hidden"),
    ]
    for payload, field in cases:
        response = client.post("/api/teacher/practice/questions", json=payload)
        assert response.status_code == 400
        assert field in response.get_json()["fields"]

    with app.app_context():
        assert Question.count_practice() == 0


def test_teacher_owns_practice_tests_and_other_teachers_cannot_touch_them(
        app, client, login):
    login(TEACHER)
    created = client.post("/api/teacher/practice/questions", json=_payload()).get_json()
    assert client.post(f"/api/questions/{created['id']}/tests",
                       json={"stdin": "z\n", "expected_stdout": "z\n"}).status_code == 201
    assert client.get(f"/api/questions/{created['id']}/tests").status_code == 200

    with app.app_context():
        User.create("Other Teacher", "other@test.local", "other-pass-1", "teacher")
    login({"name": "Other Teacher", "email": "other@test.local", "password": "other-pass-1"})
    assert client.patch(f"/api/questions/{created['id']}",
                        json={"title": "Stolen"}).status_code == 403
    assert client.delete(f"/api/questions/{created['id']}").status_code == 403
    assert client.post(f"/api/questions/{created['id']}/tests",
                       json={"stdin": "1", "expected_stdout": "1"}).status_code == 403
    assert client.get("/api/teacher/practice/questions").get_json()["questions"] == []

    with app.app_context():
        assert Question.find_by_id(created["id"]).title == "Reverse a string"

"""Practice bank list/detail API tests (US-30)."""
from app.models.exam import Exam
from app.models.question import Question
from app.models.test_case import TestCase as Case
from tests.conftest import STUDENT, TEACHER


def _practice(topic="Arrays", difficulty="Easy", title="Two Sum", **fields):
    values = {
        "exam_id": None,
        "author_id": None,
        "title": title,
        "statement": "Return the indices of the two numbers.",
        "starter_code": "def solve():\n    pass\n",
        "topic": topic,
        "difficulty": difficulty,
        "position": 1,
    }
    values.update(fields)
    return Question.create(**values)


def test_practice_bank_requires_a_student(client):
    assert client.get("/api/practice/questions").status_code == 401
    assert client.get("/api/practice/questions/1").status_code == 401


def test_practice_bank_is_students_only(client, login):
    login(TEACHER)
    assert client.get("/api/practice/questions").status_code == 403
    assert client.get("/api/practice/questions/1").status_code == 403


def test_practice_bank_lists_and_filters_questions(app, client, login, user_id):
    with app.app_context():
        easy = _practice(topic="Arrays", difficulty="Easy", title="Add Two Numbers")
        hard = _practice(topic="Arrays", difficulty="Hard", title="Median of Arrays", position=2)
        dp = _practice(topic="Dynamic Programming", difficulty="Medium",
                       title="Climbing Stairs", position=3)
        exam = Exam.create(user_id(TEACHER), "Midterm", 60)
        Question.create(exam_id=exam.id, author_id=user_id(TEACHER), title="Exam Question",
                        statement="Hidden from the bank", position=1)

    login(STUDENT)
    response = client.get("/api/practice/questions")
    assert response.status_code == 200
    body = response.get_json()
    assert [q["id"] for q in body["questions"]] == [easy.id, hard.id, dp.id]
    assert body["topics"] == ["Arrays", "Dynamic Programming"]
    assert body["difficulties"] == ["Easy", "Medium", "Hard"]

    response = client.get("/api/practice/questions?topic=Arrays&difficulty=Easy")
    assert response.status_code == 200
    assert [q["id"] for q in response.get_json()["questions"]] == [easy.id]

    response = client.get("/api/practice/questions?topic=Graphs")
    assert response.status_code == 200
    assert response.get_json()["questions"] == []


def test_practice_bank_rejects_bad_filters(client, login):
    login(STUDENT)
    response = client.get("/api/practice/questions?difficulty=Impossible")
    assert response.status_code == 400
    assert "difficulty" in response.get_json()["fields"]

    response = client.get("/api/practice/questions?topic=" + "x" * 121)
    assert response.status_code == 400
    assert "topic" in response.get_json()["fields"]


def test_practice_question_detail_shows_only_visible_tests(app, client, login):
    with app.app_context():
        question = _practice()
        Case.create(question.id, "1 2\n", "3\n", is_hidden=False)
        Case.create(question.id, "9 9\n", "18\n", is_hidden=True)

    login(STUDENT)
    response = client.get(f"/api/practice/questions/{question.id}")
    assert response.status_code == 200
    body = response.get_json()
    assert body["id"] == question.id
    assert body["title"] == "Two Sum"
    assert body["topic"] == "Arrays"
    assert body["difficulty"] == "Easy"
    assert body["sample_tests"] == [
        {"id": body["sample_tests"][0]["id"], "stdin": "1 2\n", "expected_output": "3\n"}]
    assert body["hidden_test_count"] == 1
    assert "9 9" not in response.get_data(as_text=True)
    assert "18" not in response.get_data(as_text=True)


def test_practice_detail_hides_exam_questions_and_missing_ids(app, client, login, user_id):
    with app.app_context():
        exam = Exam.create(user_id(TEACHER), "Midterm", 60)
        exam_question = Question.create(
            exam_id=exam.id, author_id=user_id(TEACHER), title="Exam Question",
            statement="Not practice", position=1)

    login(STUDENT)
    assert client.get(f"/api/practice/questions/{exam_question.id}").status_code == 404
    assert client.get("/api/practice/questions/999999").status_code == 404

"""US-04: teachers add, edit and delete questions on their own exams."""
import pytest

from app.models.question import Question
from app.models.user import User
from tests.conftest import STUDENT, TEACHER

QUESTION = {
    "title": "Reverse a string",
    "statement": "Return the input string reversed.",
    "starter_code": "def reverse(text):\n    pass\n",
    "points": 10,
    "cpu_limit": 2,
    "memory_limit": 131072,
}


def _create_exam(client):
    response = client.post("/api/exams", json={"title": "Question Bank Exam",
                                               "duration_minutes": 60})
    assert response.status_code == 201
    return response.get_json()["id"]


def _other_teacher(app):
    with app.app_context():
        return User.create("Other Teacher", "other@test.local", "other-pass-1", "teacher")


def test_teacher_can_add_a_question(client, login):
    login(TEACHER)
    exam_id = _create_exam(client)
    response = client.post(f"/api/exams/{exam_id}/questions", json=QUESTION)
    assert response.status_code == 201
    question = response.get_json()
    assert question["exam_id"] == exam_id
    assert question["title"] == QUESTION["title"]
    assert question["statement"] == QUESTION["statement"]
    assert question["starter_code"] == QUESTION["starter_code"]
    assert question["points"] == 10.0
    assert question["cpu_limit"] == 2.0
    assert question["memory_limit"] == 131072
    assert question["source"] == "teacher"
    assert question["position"] == 1
    assert question["author_id"]


def test_question_metadata_defaults_when_omitted(client, login):
    login(TEACHER)
    exam_id = _create_exam(client)
    question = client.post(f"/api/exams/{exam_id}/questions", json=QUESTION).get_json()
    assert question["topic"] == "General"
    assert question["difficulty"] == "Medium"


def test_teacher_can_add_question_with_topic_and_difficulty(client, login):
    login(TEACHER)
    exam_id = _create_exam(client)
    body = {**QUESTION, "topic": "Arrays", "difficulty": "Hard"}
    response = client.post(f"/api/exams/{exam_id}/questions", json=body)
    assert response.status_code == 201
    question = response.get_json()
    assert question["topic"] == "Arrays"
    assert question["difficulty"] == "Hard"


@pytest.mark.parametrize("body,field", [
    ({**QUESTION, "difficulty": "Impossible"}, "difficulty"),
    ({**QUESTION, "difficulty": 3}, "difficulty"),
    ({**QUESTION, "topic": 3}, "topic"),
    ({**QUESTION, "topic": "x" * 121}, "topic"),
])
def test_question_metadata_validation(client, login, body, field):
    login(TEACHER)
    exam_id = _create_exam(client)
    response = client.post(f"/api/exams/{exam_id}/questions", json=body)
    assert response.status_code == 400
    assert field in response.get_json()["fields"]


def test_teacher_can_edit_topic_and_difficulty(client, login):
    login(TEACHER)
    exam_id = _create_exam(client)
    question = client.post(f"/api/exams/{exam_id}/questions", json=QUESTION).get_json()
    response = client.patch(f"/api/questions/{question['id']}",
                            json={"topic": "Dynamic Programming", "difficulty": "Easy"})
    assert response.status_code == 200
    updated = response.get_json()
    assert updated["topic"] == "Dynamic Programming"
    assert updated["difficulty"] == "Easy"


def test_questions_get_sequential_positions(client, login):
    login(TEACHER)
    exam_id = _create_exam(client)
    first = client.post(f"/api/exams/{exam_id}/questions", json=QUESTION).get_json()
    second = client.post(f"/api/exams/{exam_id}/questions",
                         json={**QUESTION, "title": "Second"}).get_json()
    assert first["position"] == 1
    assert second["position"] == 2


@pytest.mark.parametrize("body,field", [
    ({"statement": "x", "points": 5}, "title"),
    ({"title": "x", "points": 5}, "statement"),
    ({**QUESTION, "points": 0}, "points"),
    ({**QUESTION, "points": -5}, "points"),
    ({**QUESTION, "cpu_limit": 0}, "cpu_limit"),
    ({**QUESTION, "memory_limit": 0}, "memory_limit"),
    ({**QUESTION, "memory_limit": 1.5}, "memory_limit"),
    ({**QUESTION, "title": "   "}, "title"),
])
def test_add_question_validation(client, login, body, field):
    login(TEACHER)
    exam_id = _create_exam(client)
    response = client.post(f"/api/exams/{exam_id}/questions", json=body)
    assert response.status_code == 400
    assert field in response.get_json()["fields"]


def test_cannot_add_a_question_to_a_missing_exam(client, login):
    login(TEACHER)
    response = client.post("/api/exams/999999/questions", json=QUESTION)
    assert response.status_code == 404


def test_teacher_can_edit_a_question(client, login):
    login(TEACHER)
    exam_id = _create_exam(client)
    question = client.post(f"/api/exams/{exam_id}/questions", json=QUESTION).get_json()
    response = client.patch(f"/api/questions/{question['id']}",
                            json={"title": "Reverse a list", "points": 20})
    assert response.status_code == 200
    updated = response.get_json()
    assert updated["title"] == "Reverse a list"
    assert updated["points"] == 20.0
    assert updated["statement"] == QUESTION["statement"]   # unchanged


def test_editing_requires_at_least_one_field(client, login):
    login(TEACHER)
    exam_id = _create_exam(client)
    question = client.post(f"/api/exams/{exam_id}/questions", json=QUESTION).get_json()
    response = client.patch(f"/api/questions/{question['id']}", json={})
    assert response.status_code == 400


def test_edit_validation(client, login):
    login(TEACHER)
    exam_id = _create_exam(client)
    question = client.post(f"/api/exams/{exam_id}/questions", json=QUESTION).get_json()
    response = client.patch(f"/api/questions/{question['id']}", json={"points": 0})
    assert response.status_code == 400
    assert "points" in response.get_json()["fields"]


def test_teacher_can_delete_a_question(client, app, login):
    login(TEACHER)
    exam_id = _create_exam(client)
    question = client.post(f"/api/exams/{exam_id}/questions", json=QUESTION).get_json()
    response = client.delete(f"/api/questions/{question['id']}")
    assert response.status_code == 204
    with app.app_context():
        assert Question.find_by_id(question["id"]) is None


def test_deleting_a_missing_question_is_404(client, login):
    login(TEACHER)
    assert client.delete("/api/questions/999999").status_code == 404


def test_students_cannot_add_edit_or_delete(client, login):
    login(TEACHER)
    exam_id = _create_exam(client)
    question = client.post(f"/api/exams/{exam_id}/questions", json=QUESTION).get_json()
    login(STUDENT)
    assert client.post(f"/api/exams/{exam_id}/questions", json=QUESTION).status_code == 403
    assert client.patch(f"/api/questions/{question['id']}",
                        json={"title": "Hacked"}).status_code == 403
    assert client.delete(f"/api/questions/{question['id']}").status_code == 403


def test_anonymous_cannot_touch_questions(client, login):
    login(TEACHER)
    exam_id = _create_exam(client)
    question = client.post(f"/api/exams/{exam_id}/questions", json=QUESTION).get_json()
    client.post("/logout")
    assert client.post(f"/api/exams/{exam_id}/questions", json=QUESTION).status_code == 401
    assert client.patch(f"/api/questions/{question['id']}",
                        json={"title": "Hacked"}).status_code == 401
    assert client.delete(f"/api/questions/{question['id']}").status_code == 401


def test_other_teachers_cannot_touch_someone_elses_questions(client, app, login):
    login(TEACHER)
    exam_id = _create_exam(client)
    question = client.post(f"/api/exams/{exam_id}/questions", json=QUESTION).get_json()
    other = _other_teacher(app)
    login({"name": other.name, "email": other.email, "password": "other-pass-1"})
    assert client.post(f"/api/exams/{exam_id}/questions", json=QUESTION).status_code == 403
    assert client.patch(f"/api/questions/{question['id']}",
                        json={"title": "Not mine"}).status_code == 403
    assert client.delete(f"/api/questions/{question['id']}").status_code == 403

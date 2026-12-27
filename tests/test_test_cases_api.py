"""US-05: teachers add visible sample tests, and hidden tests never leak to students."""
import pytest

from app.models.test_case import TestCase
from app.models.user import User
from tests.conftest import STUDENT, TEACHER

VISIBLE = {"stdin": "abc\n", "expected_stdout": "cba\n", "is_hidden": False}
HIDDEN = {"stdin": "hello\n", "expected_stdout": "olleh\n", "is_hidden": True}


def _exam_and_question(client):
    exam = client.post("/api/exams", json={"title": "US-05 Exam",
                                           "duration_minutes": 60}).get_json()
    question = client.post(f"/api/exams/{exam['id']}/questions", json={
        "title": "Reverse a string",
        "statement": "Return the input reversed.",
        "points": 10,
    }).get_json()
    return exam["id"], question["id"]


def _other_teacher(app):
    with app.app_context():
        return User.create("Other Teacher", "other@test.local", "other-pass-1", "teacher")


def test_teacher_can_add_a_visible_sample_test(client, login):
    login(TEACHER)
    _, question_id = _exam_and_question(client)
    response = client.post(f"/api/questions/{question_id}/tests", json=VISIBLE)
    assert response.status_code == 201
    test = response.get_json()
    assert test["stdin"] == VISIBLE["stdin"]
    assert test["expected_stdout"] == VISIBLE["expected_stdout"]
    assert test["is_hidden"] is False
    assert test["weight"] == 1.0
    assert test["position"] == 1


def test_test_cases_get_sequential_positions(client, login):
    login(TEACHER)
    _, question_id = _exam_and_question(client)
    first = client.post(f"/api/questions/{question_id}/tests", json=VISIBLE).get_json()
    second = client.post(f"/api/questions/{question_id}/tests",
                         json={**VISIBLE, "stdin": "x"}).get_json()
    assert first["position"] == 1
    assert second["position"] == 2


def test_teacher_can_add_a_hidden_test(client, login):
    login(TEACHER)
    _, question_id = _exam_and_question(client)
    test = client.post(f"/api/questions/{question_id}/tests", json=HIDDEN).get_json()
    assert test["is_hidden"] is True


def test_visible_for_question_never_returns_hidden_rows(client, app, login):
    login(TEACHER)
    _, question_id = _exam_and_question(client)
    client.post(f"/api/questions/{question_id}/tests", json=VISIBLE)
    client.post(f"/api/questions/{question_id}/tests", json=HIDDEN)
    with app.app_context():
        visible = TestCase.visible_for_question(question_id)
        every = TestCase.all_for_question(question_id)
        assert len(visible) == 1
        assert visible[0].is_hidden is False
        assert len(every) == 2
        assert TestCase.hidden_count(question_id) == 1


@pytest.mark.parametrize("body,field", [
    ({"is_hidden": False}, "stdin"),
    ({"stdin": "x", "expected_stdout": "y", "weight": 0}, "weight"),
    ({"stdin": "x", "expected_stdout": "y", "weight": "heavy"}, "weight"),
    ({"stdin": 123, "expected_stdout": "y"}, "stdin"),
    ({"stdin": "x", "expected_stdout": "y", "is_hidden": "yes"}, "is_hidden"),
])
def test_add_test_validation(client, login, body, field):
    login(TEACHER)
    _, question_id = _exam_and_question(client)
    response = client.post(f"/api/questions/{question_id}/tests", json=body)
    assert response.status_code == 400
    assert field in response.get_json()["fields"]


def test_cannot_add_a_test_to_a_missing_question(client, login):
    login(TEACHER)
    assert client.post("/api/questions/999999/tests", json=VISIBLE).status_code == 404


def test_teacher_can_edit_a_test(client, login):
    login(TEACHER)
    _, question_id = _exam_and_question(client)
    test = client.post(f"/api/questions/{question_id}/tests", json=VISIBLE).get_json()
    response = client.patch(f"/api/tests/{test['id']}",
                            json={"expected_stdout": "cba", "is_hidden": True})
    assert response.status_code == 200
    updated = response.get_json()
    assert updated["expected_stdout"] == "cba"
    assert updated["is_hidden"] is True
    assert updated["stdin"] == VISIBLE["stdin"]          # unchanged


def test_editing_requires_at_least_one_field(client, login):
    login(TEACHER)
    _, question_id = _exam_and_question(client)
    test = client.post(f"/api/questions/{question_id}/tests", json=VISIBLE).get_json()
    assert client.patch(f"/api/tests/{test['id']}", json={}).status_code == 400


def test_teacher_can_delete_a_test(client, app, login):
    login(TEACHER)
    _, question_id = _exam_and_question(client)
    test = client.post(f"/api/questions/{question_id}/tests", json=VISIBLE).get_json()
    assert client.delete(f"/api/tests/{test['id']}").status_code == 204
    with app.app_context():
        assert TestCase.find_by_id(test["id"]) is None


def test_deleting_a_missing_test_is_404(client, login):
    login(TEACHER)
    assert client.delete("/api/tests/999999").status_code == 404


def test_students_cannot_author_tests(client, login):
    login(TEACHER)
    _, question_id = _exam_and_question(client)
    test = client.post(f"/api/questions/{question_id}/tests", json=VISIBLE).get_json()
    login(STUDENT)
    assert client.post(f"/api/questions/{question_id}/tests", json=VISIBLE).status_code == 403
    assert client.patch(f"/api/tests/{test['id']}",
                        json={"is_hidden": True}).status_code == 403
    assert client.delete(f"/api/tests/{test['id']}").status_code == 403


def test_anonymous_cannot_touch_tests(client, login):
    login(TEACHER)
    _, question_id = _exam_and_question(client)
    test = client.post(f"/api/questions/{question_id}/tests", json=VISIBLE).get_json()
    client.post("/logout")
    assert client.post(f"/api/questions/{question_id}/tests", json=VISIBLE).status_code == 401
    assert client.patch(f"/api/tests/{test['id']}",
                        json={"is_hidden": True}).status_code == 401
    assert client.delete(f"/api/tests/{test['id']}").status_code == 401


def test_other_teachers_cannot_touch_someone_elses_tests(client, app, login):
    login(TEACHER)
    _, question_id = _exam_and_question(client)
    test = client.post(f"/api/questions/{question_id}/tests", json=VISIBLE).get_json()
    other = _other_teacher(app)
    login({"name": other.name, "email": other.email, "password": "other-pass-1"})
    assert client.post(f"/api/questions/{question_id}/tests", json=VISIBLE).status_code == 403
    assert client.patch(f"/api/tests/{test['id']}",
                        json={"is_hidden": True}).status_code == 403
    assert client.delete(f"/api/tests/{test['id']}").status_code == 403

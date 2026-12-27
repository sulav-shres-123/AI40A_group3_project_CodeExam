"""Practice bank list/detail API tests (US-30)."""
from app.controllers.api import practice_api
from app.models.exam import Exam
from app.models.practice_attempt import PracticeAttempt
from app.models.question import Question
from app.models.school_class import SchoolClass
from app.models.test_case import TestCase as Case
from app.services.sandbox import ACCEPTED, TestRunResult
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


def test_practice_bank_marks_fully_passed_questions_completed(app, client, login, user_id):
    with app.app_context():
        solved = _practice(title="Solved")
        partial = _practice(title="Partial", position=2)
        student_id = user_id(STUDENT)
        PracticeAttempt.create(student_id, solved.id, "pass", "completed", 2, 2)
        PracticeAttempt.create(student_id, partial.id, "half", "completed", 1, 2)

    login(STUDENT)
    body = client.get("/api/practice/questions").get_json()
    completed = {item["title"]: item["completed"] for item in body["questions"]}
    assert completed == {"Solved": True, "Partial": False}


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


def test_practice_bank_reuses_only_closed_or_archived_assigned_exam_questions(
        app, client, login, user_id):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        student_id = user_id(STUDENT)
        class_a = SchoolClass.create("CS200", "A", teacher_id)
        class_a.add_student(student_id)
        bank_question = _practice(topic="Arrays", difficulty="Easy",
                                  title="Bank Question", position=1)

        def exam_question(status, title, assigned=True, topic="Graphs", difficulty="Hard"):
            exam = Exam.create(teacher_id, title + " exam", 60, status=status)
            if assigned:
                exam.set_classes([class_a.id])
            return Question.create(
                exam_id=exam.id, author_id=teacher_id, title=title,
                statement="Reused practice question.", position=1,
                topic=topic, difficulty=difficulty)

        closed = exam_question("closed", "Closed")
        archived = exam_question("archived", "Archived")
        draft = exam_question("draft", "Draft", topic="Draft Topic")
        published = exam_question("published", "Published", topic="Published Topic")
        unassigned = exam_question("closed", "Unassigned", assigned=False,
                                   topic="Other Topic")

    login(STUDENT)
    body = client.get("/api/practice/questions").get_json()
    assert {q["id"] for q in body["questions"]} == {bank_question.id, closed.id, archived.id}
    assert draft.id not in {q["id"] for q in body["questions"]}
    assert published.id not in {q["id"] for q in body["questions"]}
    assert unassigned.id not in {q["id"] for q in body["questions"]}
    assert body["topics"] == ["Arrays", "Graphs"]

    hard = client.get("/api/practice/questions?topic=Graphs&difficulty=Hard").get_json()
    assert {q["id"] for q in hard["questions"]} == {closed.id, archived.id}

    assert client.get(f"/api/practice/questions/{closed.id}").status_code == 200
    assert client.get(f"/api/practice/questions/{archived.id}").status_code == 200
    assert client.get(f"/api/practice/questions/{draft.id}").status_code == 404
    assert client.get(f"/api/practice/questions/{published.id}").status_code == 404
    assert client.get(f"/api/practice/questions/{unassigned.id}").status_code == 404


def test_student_can_attempt_a_closed_assigned_exam_question(
        app, client, login, user_id, monkeypatch):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        student_id = user_id(STUDENT)
        class_a = SchoolClass.create("CS200", "A", teacher_id)
        class_a.add_student(student_id)
        exam = Exam.create(teacher_id, "Closed exam", 60, status="closed")
        exam.set_classes([class_a.id])
        question = Question.create(
            exam_id=exam.id, author_id=teacher_id, title="Closed Question",
            statement="Try it again.", position=1, topic="Graphs", difficulty="Medium")
        Case.create(question.id, "2 3\n", "5\n", is_hidden=False)

    def fake_grade(question, code):
        tests = Case.all_for_question(question.id)
        return tests, [TestRunResult(test.id, ACCEPTED, "5\n", "", 5, 100, "tok")
                       for test in tests]

    monkeypatch.setattr(practice_api.practice, "grade", fake_grade)
    login(STUDENT)
    response = client.post(f"/api/practice/questions/{question.id}/attempts",
                           json={"code": "print(5)"})
    assert response.status_code == 201
    assert response.get_json()["attempt"]["tests_passed"] == 1

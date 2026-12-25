"""US-32 complete homework: class access, due date, saved work and late attempts."""
from datetime import datetime

from app.controllers.api import homework_api
from app.models.homework_assignment import HomeworkAssignment
from app.models.homework_snapshot import HomeworkSnapshot
from app.models.practice_attempt import PracticeAttempt
from app.models.question import Question
from app.models.school_class import SchoolClass
from app.models.test_case import TestCase as Case
from app.models.user import User
from app.services.sandbox import ACCEPTED, WRONG_ANSWER, TestRunResult
from tests.conftest import STUDENT, TEACHER


def _homework(app, user_id, due_at, *, in_class=True, with_tests=True):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        student_id = user_id(STUDENT)
        school_class = SchoolClass.create("CS201", "A", teacher_id)
        if in_class:
            school_class.add_student(student_id)
        question = Question.create(
            exam_id=None, author_id=teacher_id, title="Reverse a word",
            statement="Print the word reversed.", position=1, topic="Strings",
            difficulty="Easy", starter_code="print('')\n")
        if with_tests:
            Case.create(question.id, "abc\n", "cba\n", is_hidden=False)
            Case.create(question.id, "ab\n", "ba\n", is_hidden=True)
        homework = HomeworkAssignment.create(
            teacher_id, school_class.id, "Week 1 homework", due_at)
        homework.set_questions([question.id])
        return homework.id, question.id, school_class.id


def _results(tests, statuses):
    return [
        TestRunResult(test.id, status, f"out-{position}", "", 10, 1000, f"tok-{position}")
        for position, (test, status) in enumerate(zip(tests, statuses), start=1)
    ]


def _login_other_student(client, app):
    with app.app_context():
        User.create("Other Student", "other-student@test.local", "other-pass-1", "student")
    return client.post("/login", data={
        "email": "other-student@test.local", "password": "other-pass-1"})


def test_homework_page_shows_due_date_and_practice_editor(app, client, login, user_id,
                                                          monkeypatch):
    fixed = datetime(2026, 12, 20, 10, 0, 0)
    monkeypatch.setattr("app.services.clock.now", lambda: fixed)
    due = datetime(2026, 12, 19, 12, 0, 0)
    homework_id, question_id, _ = _homework(app, user_id, due)

    login(STUDENT)
    response = client.get(f"/homework/{homework_id}")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert 'data-mode="homework"' in page
    assert f'data-homework-id="{homework_id}"' in page
    assert f'data-question-id="{question_id}"' in page
    assert 'id="homeworkDue"' in page
    assert "2026-12-19 12:00 UTC" in page
    assert "Week 1 homework" in page
    assert 'id="submitAttempt"' in page
    assert "exam_workspace.js" in page
    assert "No timer" in page
    assert "Late submissions are accepted and marked as late" in page
    assert 'id="examTimer"' not in page


def test_homework_is_only_for_students_in_the_assigned_class(app, client, login, user_id):
    homework_id, question_id, _ = _homework(
        app, user_id, datetime(2026, 12, 25, 12, 0), in_class=False)

    login(STUDENT)
    assert client.get(f"/homework/{homework_id}").status_code == 403
    assert client.get(f"/api/homework/{homework_id}").status_code == 403
    assert client.post(f"/api/homework/{homework_id}/attempt",
                       json={"question_id": question_id, "code": "print(1)"}).status_code == 403

    _login_other_student(client, app)
    assert client.get(f"/homework/{homework_id}").status_code == 403
    assert client.get(f"/api/homework/{homework_id}").status_code == 403
    assert client.get("/api/homework").get_json()["homework"] == []

    login(TEACHER)
    assert client.get(f"/api/homework/{homework_id}").status_code == 403


def test_homework_page_and_api_are_missing_for_unknown_homework(app, client, login):
    login(STUDENT)
    assert client.get("/homework/999999").status_code == 404
    assert client.get("/api/homework/999999").status_code == 404
    assert client.post("/api/homework/999999/attempt",
                       json={"code": "print(1)"}).status_code == 404


def test_student_homework_page_requires_login(client):
    response = client.get("/homework/1")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_saved_work_is_restored_when_returning_to_homework(app, client, login, user_id):
    homework_id, question_id, _ = _homework(
        app, user_id, datetime(2026, 12, 25, 12, 0))
    login(STUDENT)

    first = client.get(f"/api/homework/{homework_id}").get_json()
    assert first["question"]["saved_code"] is None
    assert first["due_at"] == "2026-12-25T12:00:00"

    saved = client.put(
        f"/api/homework/{homework_id}/questions/{question_id}/code",
        json={"code": "print('my draft')\n"})
    assert saved.status_code == 201
    assert saved.get_json()["saved_at"]

    again = client.get(f"/api/homework/{homework_id}").get_json()
    assert again["saved_code"] == "print('my draft')\n"
    assert again["question"]["saved_code"] == "print('my draft')\n"

    with app.app_context():
        snapshot = HomeworkSnapshot.latest_for(homework_id, user_id(STUDENT), question_id)
        assert snapshot is not None
        assert snapshot.code == "print('my draft')\n"


def test_saving_empty_or_invalid_homework_work_is_rejected(app, client, login, user_id):
    homework_id, question_id, _ = _homework(
        app, user_id, datetime(2026, 12, 25, 12, 0))
    login(STUDENT)
    assert client.put(f"/api/homework/{homework_id}/questions/{question_id}/code",
                      json={"code": "   "}).status_code == 400
    assert client.put(f"/api/homework/{homework_id}/code",
                      json={"question_id": "not-a-number", "code": "print(1)"}
                      ).status_code == 400
    assert client.post(f"/api/homework/{homework_id}/quiz", json={}).status_code == 404


def test_late_attempt_is_accepted_and_marked_late(app, client, login, user_id, monkeypatch):
    fixed = datetime(2026, 12, 20, 10, 0, 0)
    monkeypatch.setattr("app.services.clock.now", lambda: fixed)
    due = datetime(2026, 12, 19, 12, 0, 0)
    homework_id, question_id, _ = _homework(app, user_id, due)

    def fake_grade(question, code):
        tests = Case.all_for_question(question.id)
        return tests, _results(tests, [ACCEPTED, WRONG_ANSWER])

    monkeypatch.setattr(homework_api.practice, "grade", fake_grade)
    login(STUDENT)
    response = client.post(f"/api/homework/{homework_id}/attempt",
                           json={"question_id": question_id, "code": "print('cba')"})
    assert response.status_code == 201
    body = response.get_json()
    assert body["late"] is True
    assert body["due_at"] == "2026-12-19T12:00:00"
    assert body["attempt"]["is_late"] is True
    assert body["attempt"]["late"] is True
    assert body["homework_id"] == homework_id
    assert body["attempt"]["attempted_at"] == "2026-12-20T10:00:00"
    assert body["attempt"]["tests_passed"] == 1
    assert body["results"][1]["is_hidden"] is True
    assert "out-2" not in response.get_data(as_text=True)

    with app.app_context():
        attempts = PracticeAttempt.list_for_homework(homework_id, user_id(STUDENT))
        assert len(attempts) == 1
        assert attempts[0].homework_id == homework_id
        assert attempts[0].is_late is True
        assert attempts[0].code == "print('cba')"
        snapshot = HomeworkSnapshot.latest_for(homework_id, user_id(STUDENT), question_id)
        assert snapshot.code == "print('cba')"

    history = client.get("/api/practice/history").get_json()["attempts"]
    assert history[0]["homework_id"] == homework_id
    assert history[0]["is_late"] is True


def test_on_time_attempt_is_not_marked_late(app, client, login, user_id, monkeypatch):
    fixed = datetime(2026, 12, 19, 10, 0, 0)
    monkeypatch.setattr("app.services.clock.now", lambda: fixed)
    due = datetime(2026, 12, 19, 12, 0, 0)
    homework_id, question_id, _ = _homework(app, user_id, due)

    def fake_grade(question, code):
        tests = Case.all_for_question(question.id)
        return tests, _results(tests, [ACCEPTED, ACCEPTED])

    monkeypatch.setattr(homework_api.practice, "grade", fake_grade)
    login(STUDENT)
    response = client.post(f"/api/homework/{homework_id}/attempt",
                           json={"question_id": question_id, "code": "print('cba')"})
    assert response.status_code == 201
    assert response.get_json()["late"] is False
    assert response.get_json()["attempt"]["is_late"] is False
    with app.app_context():
        attempt = PracticeAttempt.latest_for_homework(
            homework_id, user_id(STUDENT), question_id)
        assert attempt.is_late is False


def test_homework_attempt_validation_rejects_empty_code_and_unknown_question(
        app, client, login, user_id, monkeypatch):
    homework_id, question_id, _ = _homework(
        app, user_id, datetime(2026, 12, 25, 12, 0))
    called = {"n": 0}

    def fake_grade(*args, **kwargs):
        called["n"] += 1
        return [], []

    monkeypatch.setattr(homework_api.practice, "grade", fake_grade)
    login(STUDENT)
    assert client.post(f"/api/homework/{homework_id}/attempt",
                       json={"question_id": question_id, "code": "  "}).status_code == 400
    assert client.post(f"/api/homework/{homework_id}/attempt",
                       json={"question_id": 999999, "code": "print(1)"}).status_code == 404
    assert called["n"] == 0


def test_student_practice_page_lists_assigned_homework(app, client, login, user_id):
    homework_id, _, _ = _homework(app, user_id, datetime(2026, 12, 25, 12, 0))
    login(STUDENT)
    page = client.get("/student/practice").get_data(as_text=True)
    assert "Assigned homework" in page
    assert "Week 1 homework" in page
    assert f'href="/homework/{homework_id}"' in page
    assert "2026-12-25 12:00 UTC" in page

    listed = client.get("/api/homework").get_json()["homework"]
    assert [item["id"] for item in listed] == [homework_id]
    assert listed[0]["question_count"] == 1


def test_teacher_can_assign_homework_and_validation_is_enforced(app, client, login, user_id):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        school_class = SchoolClass.create("CS202", "B", teacher_id)
        question = Question.create(
            exam_id=None, author_id=teacher_id, title="Sum two",
            statement="Print the sum.", position=1)
        class_id, question_id = school_class.id, question.id

    login(STUDENT)
    assert client.post("/api/teacher/homework", json={}).status_code == 403

    login(TEACHER)
    bad = client.post("/api/teacher/homework", json={
        "title": "", "class_id": class_id, "due_at": "not-a-date", "question_ids": []})
    assert bad.status_code == 400
    fields = bad.get_json()["fields"]
    assert {"title", "due_at", "question_ids"} <= set(fields)

    created = client.post("/api/teacher/homework", json={
        "title": "Week 2", "class_id": class_id,
        "due_at": "2026-12-25T12:00:00Z", "question_ids": [question_id]})
    assert created.status_code == 201
    body = created.get_json()
    assert body["title"] == "Week 2"
    assert body["question_ids"] == [question_id]
    assert body["due_at"] == "2026-12-25T12:00:00"
    assert client.get("/api/teacher/homework").get_json()["homework"][0]["id"] == body["id"]


def test_a_question_is_done_once_an_attempt_passes_every_test(app, client, login, user_id,
                                                              monkeypatch):
    """#34: the homework API says which questions are done, and only for this homework."""
    monkeypatch.setattr("app.services.clock.now", lambda: datetime(2026, 12, 18, 10, 0, 0))
    homework_id, question_id, _ = _homework(app, user_id, datetime(2026, 12, 19, 12, 0, 0))
    outcome = {"statuses": [ACCEPTED, WRONG_ANSWER]}

    def fake_grade(question, code):
        tests = Case.all_for_question(question.id)
        return tests, _results(tests, outcome["statuses"])

    monkeypatch.setattr(homework_api.practice, "grade", fake_grade)
    login(STUDENT)
    assert client.get(f"/api/homework/{homework_id}").get_json()["questions"][0]["completed"] is False

    client.post(f"/api/homework/{homework_id}/attempt",
                json={"question_id": question_id, "code": "print('x')"})
    assert client.get(f"/api/homework/{homework_id}").get_json()["questions"][0]["completed"] is False

    outcome["statuses"] = [ACCEPTED, ACCEPTED]
    response = client.post(f"/api/homework/{homework_id}/attempt",
                           json={"question_id": question_id, "code": "print('cba')"})
    hidden = response.get_json()["results"][1]
    assert hidden["time_ms"] == 10 and "stdout" not in hidden     # #50: a time, no output
    assert client.get(f"/api/homework/{homework_id}").get_json()["questions"][0]["completed"] is True
    detail = client.get(f"/api/homework/{homework_id}/questions/{question_id}").get_json()
    assert detail["completed"] is True

    # homework attempts don't mark the same question done in practice (#48)
    with app.app_context():
        assert PracticeAttempt.completed_question_ids(user_id(STUDENT), practice_only=True) == set()

"""US-34: the class discussion API. Only members and the teacher get in; an active
student exam blocks the board until the session ends."""
from datetime import datetime, timedelta

import pytest

from app.database import get_db
from app.models.exam import Exam
from app.models.exam_session import ExamSession
from app.models.question import Question
from app.models.school_class import SchoolClass
from tests.conftest import ADMIN, STUDENT, TEACHER

NOW = datetime(2026, 12, 21, 10, 0)


@pytest.fixture
def world(app, user_id, make_user):
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    other_student = make_user("student")
    other_teacher = make_user("teacher")
    with app.app_context():
        school_class = SchoolClass.create("CS200", "A", teacher)
        school_class.add_student(student)
        exam = Exam.create(teacher, "Midterm", 60, status="published")
        question = Question.create(exam.id, teacher, "Reverse", "Reverse it.", points=10)
        practice = Question.create(None, teacher, "Warm up", "Add two numbers.", points=5)
    return {"class": school_class.id, "teacher": teacher, "student": student,
            "other_student": other_student, "other_teacher": other_teacher,
            "exam": exam.id, "question": question.id, "practice": practice.id}


def set_now(monkeypatch, moment):
    monkeypatch.setattr("app.services.clock.now", lambda: moment)


def start_session(app, exam_id, student_id, started, deadline, status="active"):
    with app.app_context():
        session = ExamSession.create(exam_id, student_id, started, deadline)
        if status != "active":
            session.save(status=status, submitted_at=started)
        return session.id


def url(world):
    return f"/api/classes/{world['class']}/discussion"


def login_extra(client, app, user_id):
    with app.app_context():
        email = get_db().fetch_one("SELECT email FROM users WHERE id = %s",
                                   (user_id,))["email"]
    client.post("/login", data={"email": email, "password": "extra-pass-1"})


def test_member_student_posts_and_reads_the_board(client, login, world, monkeypatch):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    created = client.post(url(world), json={"body": "  How do I start Q1?  ",
                                            "question_id": world["practice"]})
    assert created.status_code == 201
    post = created.get_json()
    assert post["author"] == "Test Student"
    assert post["body"] == "How do I start Q1?"
    assert post["question_id"] == world["practice"]
    assert post["question_title"] == "Warm up"
    assert post["created_at"] == NOW.isoformat()

    response = client.get(url(world))
    assert response.status_code == 200
    body = response.get_json()
    assert body["class"]["id"] == world["class"]
    assert [(item["id"], item["author"], item["body"]) for item in body["posts"]] == [
        (post["id"], "Test Student", "How do I start Q1?")]
    assert "Warm up" in [item["title"] for item in body["questions"]]


def test_class_teacher_posts_and_reads_the_board(client, login, world, monkeypatch):
    set_now(monkeypatch, NOW)
    login(TEACHER)
    response = client.post(url(world), json={"body": "Welcome!", "question_id": None})
    assert response.status_code == 201
    assert response.get_json()["author"] == "Test Teacher"
    assert client.get(url(world)).get_json()["posts"][0]["body"] == "Welcome!"


def test_posts_are_listed_oldest_first(client, login, world, monkeypatch):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    assert client.post(url(world), json={"body": "first"}).status_code == 201
    set_now(monkeypatch, NOW + timedelta(minutes=5))
    assert client.post(url(world), json={"body": "second"}).status_code == 201
    posts = client.get(url(world)).get_json()["posts"]
    assert [item["body"] for item in posts] == ["first", "second"]


def test_outsider_students_and_other_teachers_get_403(app, client, world, monkeypatch):
    set_now(monkeypatch, NOW)
    login_extra(client, app, world["other_student"])
    assert client.get(url(world)).status_code == 403
    assert client.post(url(world), json={"body": "let me in"}).status_code == 403

    client.post("/logout")
    login_extra(client, app, world["other_teacher"])
    assert client.get(url(world)).status_code == 403
    assert client.post(url(world), json={"body": "let me in"}).status_code == 403


def test_visitors_get_401_and_admins_get_403(client, login, world):
    assert client.get(url(world)).status_code == 401
    assert client.post(url(world), json={"body": "hi"}).status_code == 401
    login(ADMIN)
    assert client.get(url(world)).status_code == 403
    assert client.post(url(world), json={"body": "hi"}).status_code == 403


def test_missing_class_is_404(client, login):
    login(STUDENT)
    assert client.get("/api/classes/99999/discussion").status_code == 404
    assert client.post("/api/classes/99999/discussion", json={"body": "hi"}).status_code == 404


def test_active_exam_blocks_the_board_for_that_student(app, client, login, world, monkeypatch):
    start = NOW - timedelta(minutes=10)
    deadline = NOW + timedelta(minutes=50)
    start_session(app, world["exam"], world["student"], start, deadline)
    set_now(monkeypatch, NOW)
    login(STUDENT)
    response = client.get(url(world))
    assert response.status_code == 403
    assert response.get_json()["message"] == "Discussion is not available during an active exam."
    posted = client.post(url(world), json={"body": "sneaky"})
    assert posted.status_code == 403
    assert posted.get_json()["message"] == "Discussion is not available during an active exam."


def test_board_reopens_after_the_deadline(app, client, login, world, monkeypatch):
    start = NOW - timedelta(minutes=90)
    deadline = NOW - timedelta(minutes=30)
    start_session(app, world["exam"], world["student"], start, deadline)
    set_now(monkeypatch, NOW)
    login(STUDENT)
    assert client.get(url(world)).status_code == 200
    assert client.post(url(world), json={"body": "after exam"}).status_code == 201


def test_board_reopens_after_submission(app, client, login, world, monkeypatch):
    start = NOW - timedelta(minutes=10)
    deadline = NOW + timedelta(minutes=50)
    start_session(app, world["exam"], world["student"], start, deadline, status="submitted")
    set_now(monkeypatch, NOW)
    login(STUDENT)
    assert client.get(url(world)).status_code == 200


def test_teacher_is_not_blocked_by_a_students_exam(app, client, login, world, monkeypatch):
    start_session(app, world["exam"], world["student"], NOW, NOW + timedelta(minutes=60))
    set_now(monkeypatch, NOW)
    login(TEACHER)
    assert client.get(url(world)).status_code == 200
    assert client.post(url(world), json={"body": "Good luck"}).status_code == 201


@pytest.mark.parametrize("body", [None, "", "   ", 5, "x" * 2001])
def test_invalid_post_body_is_400(client, login, world, monkeypatch, body):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    response = client.post(url(world), json={"body": body})
    assert response.status_code == 400
    assert "body" in response.get_json()["fields"]


@pytest.mark.parametrize("question_id", [0, -1, "abc", True, 99999])
def test_invalid_question_tag_is_400(client, login, world, monkeypatch, question_id):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    response = client.post(url(world), json={"body": "hi", "question_id": question_id})
    assert response.status_code == 400
    assert "question_id" in response.get_json()["fields"]


def test_any_existing_question_can_be_tagged(client, login, world, monkeypatch):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    response = client.post(url(world),
                           json={"body": "About the midterm", "question_id": world["question"]})
    assert response.status_code == 201
    body = response.get_json()
    assert body["question_id"] == world["question"]
    assert body["question_title"] == "Reverse"

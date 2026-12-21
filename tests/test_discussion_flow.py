"""US-34 acceptance: discussion posts stay inside a class, outsiders get 403, and a
student's active exam blocks the board from the API and the page."""
from datetime import datetime, timedelta

import pytest

from app.database import get_db
from app.models.exam import Exam
from app.models.exam_session import ExamSession
from app.models.question import Question
from app.models.school_class import SchoolClass
from tests.conftest import STUDENT, TEACHER

NOW = datetime(2026, 12, 21, 12, 0)


@pytest.fixture
def two_classes(app, user_id, make_user):
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    classmate = make_user("student")
    outsider = make_user("student")
    with app.app_context():
        cs200 = SchoolClass.create("CS200", "A", teacher)
        cs300 = SchoolClass.create("CS300", "B", teacher)
        for person in (student, classmate):
            cs200.add_student(person)
        cs300.add_student(outsider)
        exam = Exam.create(teacher, "Midterm", 60, status="published")
        question = Question.create(exam.id, teacher, "Reverse", "Reverse it.", points=10)
    return {"teacher": teacher, "student": student, "classmate": classmate,
            "outsider": outsider, "cs200": cs200.id, "cs300": cs300.id,
            "exam": exam.id, "question": question.id}


def set_now(monkeypatch, moment):
    monkeypatch.setattr("app.services.clock.now", lambda: moment)


def login_extra(client, app, user_id):
    with app.app_context():
        email = get_db().fetch_one("SELECT email FROM users WHERE id = %s",
                                   (user_id,))["email"]
    client.post("/login", data={"email": email, "password": "extra-pass-1"})


def url(class_id):
    return f"/api/classes/{class_id}/discussion"


def test_class_members_and_teacher_share_one_board_while_other_classes_stay_separate(
        app, client, login, two_classes, monkeypatch):
    set_now(monkeypatch, NOW)
    login_extra(client, app, two_classes["classmate"])
    first = client.post(url(two_classes["cs200"]),
                        json={"body": "Who else is stuck on Q1?",
                              "question_id": two_classes["question"]})
    assert first.status_code == 201

    client.post("/logout")
    login(TEACHER)
    reply = client.post(url(two_classes["cs200"]),
                        json={"body": "Start with the input reading.", "question_id": None})
    assert reply.status_code == 201
    board = client.get(url(two_classes["cs200"])).get_json()
    assert [post["body"] for post in board["posts"]] == [
        "Who else is stuck on Q1?", "Start with the input reading."]
    assert [post["author"] for post in board["posts"]] == [
        "Extra student 1", "Test Teacher"]
    assert board["posts"][0]["question_title"] == "Reverse"

    client.post("/logout")
    login(STUDENT)
    assert [post["body"] for post in client.get(url(two_classes["cs200"])).get_json()["posts"]] == [
        "Who else is stuck on Q1?", "Start with the input reading."]
    assert client.get(url(two_classes["cs300"])).status_code == 403


def test_outsiders_get_403_on_both_read_and_post(app, client, two_classes, monkeypatch):
    set_now(monkeypatch, NOW)
    login_extra(client, app, two_classes["outsider"])
    assert client.get(url(two_classes["cs200"])).status_code == 403
    assert client.post(url(two_classes["cs200"]), json={"body": "hello"}).status_code == 403
    # Their own class still works.
    mine = client.post(url(two_classes["cs300"]), json={"body": "my class"})
    assert mine.status_code == 201


def test_active_exam_blocks_the_student_board_on_api_and_page(app, client, login,
                                                             two_classes, monkeypatch):
    with app.app_context():
        ExamSession.create(two_classes["exam"], two_classes["student"],
                           NOW - timedelta(minutes=5), NOW + timedelta(minutes=55))
    set_now(monkeypatch, NOW)
    login(STUDENT)
    assert client.get(url(two_classes["cs200"])).status_code == 403
    assert client.post(url(two_classes["cs200"]), json={"body": "during exam"}).status_code == 403

    page = client.get("/student/discussion")
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert "Discussion is paused during an exam" in html
    assert 'id="discussionForm"' not in html


def test_board_works_again_after_the_exam_ends(app, client, login, two_classes, monkeypatch):
    with app.app_context():
        ExamSession.create(two_classes["exam"], two_classes["student"],
                           NOW - timedelta(minutes=5), NOW + timedelta(minutes=55))
    set_now(monkeypatch, NOW + timedelta(minutes=60))
    login(STUDENT)
    assert client.get(url(two_classes["cs200"])).status_code == 200
    assert client.post(url(two_classes["cs200"]),
                       json={"body": "Exam is done, how did you do?"}).status_code == 201


def test_posts_are_rendered_with_text_content_and_polled(client, login, two_classes):
    login(STUDENT)
    js = client.get("/static/js/discussion.js").data.decode("utf-8")
    assert "/api/classes/" in js
    assert '"/discussion"' in js
    assert "setInterval" in js
    assert "textContent" in js
    assert "innerHTML" not in js

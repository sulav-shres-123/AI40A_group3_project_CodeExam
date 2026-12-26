"""Teacher homework pages (US-31)."""
from datetime import datetime

from app.models.homework_assignment import HomeworkAssignment
from app.models.question import Question
from app.models.school_class import SchoolClass
from tests.conftest import STUDENT, TEACHER


def _practice_question(teacher_id, title, position):
    return Question.create(
        exam_id=None, author_id=teacher_id, title=title, statement="Solve it.",
        position=position, topic="Arrays", difficulty="Easy")


def test_homework_pages_are_teachers_only(client, login):
    for path in ("/teacher/homework", "/teacher/homework/new",
                 "/teacher/homework/1"):
        response = client.get(path)
        assert response.status_code == 302
        assert "/login" in response.headers["Location"]

    login(STUDENT)
    for path in ("/teacher/homework", "/teacher/homework/new",
                 "/teacher/homework/1"):
        assert client.get(path).status_code == 403


def test_homework_list_shows_only_the_teachers_assignments(
        app, client, login, user_id, make_user):
    other_teacher = make_user("teacher")
    with app.app_context():
        teacher_id = user_id(TEACHER)
        own_class = SchoolClass.create("CS204", "A", teacher_id)
        other_class = SchoolClass.create("CS999", "Z", other_teacher)
        question = _practice_question(teacher_id, "Reverse", 1)

        homework = HomeworkAssignment.create(
            teacher_id, own_class.id, "Week 1", datetime(2026, 12, 22, 12, 0))
        homework.set_questions([question.id])
        other = HomeworkAssignment.create(
            other_teacher, other_class.id, "Another teacher's homework",
            datetime(2026, 12, 23, 12, 0))
        other.set_questions([question.id])

        homework_id = homework.id

    login(TEACHER)
    response = client.get("/teacher/homework")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "Week 1" in page
    assert "CS204" in page
    assert "1 question" in page
    assert "2026-12-22 12:00 UTC" in page
    assert f'href="/teacher/homework/{homework_id}"' in page
    assert "Another teacher&#39;s homework" not in page
    assert "CS999" not in page
    assert "homework.css" in page
    assert 'id="navHomework"' in page
    assert 'class="nav-link" id="navHomework"' in page
    assert 'id="navHomework" href="/teacher/homework" aria-current="page"' in page


def test_homework_list_has_an_empty_state(client, login):
    login(TEACHER)
    response = client.get("/teacher/homework")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert 'class="page-head"' in page
    assert 'class="panel empty"' in page
    assert 'id="homeworkEmpty"' in page
    assert "No homework assigned yet" in page
    assert 'href="/teacher/homework/new"' in page



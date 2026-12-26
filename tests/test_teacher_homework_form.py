"""US-58: the teacher "Assign homework" page writes into the shared homework tables.

These tests came from the US-33 branch's test_homework.py. That file was replaced by the
dev version during the merge fix, so the teacher form tests now live here on their own.
"""
from datetime import datetime

from werkzeug.datastructures import MultiDict

from app.models.homework_assignment import HomeworkAssignment
from app.models.question import Question
from app.models.school_class import SchoolClass
from tests.conftest import STUDENT, TEACHER


def _form(school_class_id, question_ids, **overrides):
    if isinstance(question_ids, (int, str)):
        question_ids = [question_ids]
    values = {
        "title": "Week 2 homework",
        "class_id": str(school_class_id),
        "due_at": "2026-12-20T10:00",
        "question_ids": [str(question_id) for question_id in question_ids],
    }
    values.update(overrides)
    return MultiDict([(key, item) for key, items in values.items()
                      for item in (items if isinstance(items, list) else [items])])


def _class_and_question(app, user_id, *, enroll_student=False):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        school_class = SchoolClass.create("CS200", "A", teacher_id)
        if enroll_student:
            school_class.add_student(user_id(STUDENT))
        question = Question.create(exam_id=None, author_id=teacher_id, title="Two sum",
                                   statement="Print 5.", position=1)
        return school_class.id, question.id


def test_teacher_assigns_homework_from_the_homework_page(app, client, login, user_id):
    class_id, question_id = _class_and_question(app, user_id)

    login(TEACHER)
    page = client.get("/homework/new").get_data(as_text=True)
    assert "Assign homework" in page
    assert 'id="homeworkForm"' in page
    assert 'name="due_at"' in page
    assert "Two sum" in page

    response = client.post("/homework/new", data=_form(class_id, [question_id]))
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/homework/new")

    with app.app_context():
        items = HomeworkAssignment.list_for_teacher(user_id(TEACHER))
        assert len(items) == 1
        homework = items[0]
        assert homework.title == "Week 2 homework"
        assert homework.class_id == class_id
        assert homework.due_at == datetime(2026, 12, 20, 10, 0)
        assert homework.question_ids() == [question_id]

    page = client.get("/homework/new").get_data(as_text=True)
    assert "Week 2 homework" in page
    assert "CS200" in page


def test_homework_from_the_teacher_page_reaches_the_student(app, client, login, user_id):
    class_id, question_id = _class_and_question(app, user_id, enroll_student=True)
    login(TEACHER)
    assert client.post("/homework/new", data=_form(class_id, [question_id])).status_code == 302
    with app.app_context():
        homework_id = HomeworkAssignment.list_for_teacher(user_id(TEACHER))[0].id

    login(STUDENT)
    page = client.get("/student/practice").get_data(as_text=True)
    assert "Week 2 homework" in page
    assert f"/homework/{homework_id}" in page
    assert client.get(f"/homework/{homework_id}").status_code == 200
    assert client.get(f"/api/homework/{homework_id}").status_code == 200


def test_teacher_homework_form_validates_own_class_and_practice_questions(
        app, client, login, user_id, make_user):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        school_class = SchoolClass.create("CS200", "A", teacher_id)
        other_class = SchoolClass.create("CS300", "B", make_user("teacher"))
        practice = Question.create(exam_id=None, author_id=teacher_id, title="Practice",
                                   statement="Do it.", position=1)
        from app.models.exam import Exam
        exam = Exam.create(teacher_id, "Midterm", 60)
        exam_question = Question.create(exam_id=exam.id, author_id=teacher_id,
                                        title="Exam Question", statement="No.",
                                        position=1)
        ok_ids = (school_class.id, practice.id)
        bad_class = (other_class.id, practice.id)
        exam_ids = (school_class.id, exam_question.id)

    login(TEACHER)
    invalid_forms = [
        _form(*ok_ids, title=""),
        _form(*ok_ids, due_at=""),
        _form(*ok_ids, due_at="not-a-date"),
        _form(ok_ids[0], []),
        _form(*bad_class),
        _form(*exam_ids),
    ]
    for data in invalid_forms:
        assert client.post("/homework/new", data=data).status_code == 400

    with app.app_context():
        assert HomeworkAssignment.list_for_teacher(user_id(TEACHER)) == []

    assert client.post("/homework/new", data=_form(*ok_ids)).status_code == 302
    with app.app_context():
        assert len(HomeworkAssignment.list_for_teacher(user_id(TEACHER))) == 1


def test_teacher_edits_own_homework_and_other_teachers_cannot(
        app, client, login, user_id, make_user):
    class_id, question_id = _class_and_question(app, user_id)
    other_teacher = make_user("teacher")
    with app.app_context():
        other_class_id = SchoolClass.create("CS300", "B", other_teacher).id
        homework = HomeworkAssignment.create(user_id(TEACHER), class_id,
                                             "Linked list homework", datetime(2026, 12, 20))
        homework.set_questions([question_id])
        homework_id = homework.id

    login(TEACHER)
    page = client.get(f"/homework/{homework_id}/edit")
    assert page.status_code == 200
    assert "Linked list homework" in page.get_data(as_text=True)

    moved = _form(class_id, [question_id], title="Updated homework",
                  class_id=str(other_class_id))
    assert client.post(f"/homework/{homework_id}/edit", data=moved).status_code == 400

    updated = _form(class_id, [question_id], title="Updated homework")
    assert client.post(f"/homework/{homework_id}/edit", data=updated).status_code == 302
    with app.app_context():
        assert HomeworkAssignment.find_by_id(homework_id).title == "Updated homework"

    login({"name": "Other Teacher", "email": "extra1-teacher@test.local",
           "password": "extra-pass-1"})
    assert client.get(f"/homework/{homework_id}/edit").status_code == 403
    stolen = _form(class_id, [question_id], title="Stolen")
    assert client.post(f"/homework/{homework_id}/edit", data=stolen).status_code == 403
    assert client.get("/homework/999999/edit").status_code == 404


def test_students_cannot_open_the_teacher_homework_page(client, login):
    login(STUDENT)
    assert client.get("/homework/new").status_code == 403


def test_homework_form_links_to_list_and_attempts(app, client, login, user_id):
    class_id, question_id = _class_and_question(app, user_id)
    login(TEACHER)
    assert client.post("/homework/new", data=_form(class_id, [question_id])).status_code == 302
    with app.app_context():
        homework_id = HomeworkAssignment.list_for_teacher(user_id(TEACHER))[0].id

    page = client.get("/homework/new").get_data(as_text=True)
    assert 'href="/teacher/homework"' in page
    assert f'href="/teacher/homework/{homework_id}"' in page
    assert "Attempts" in page

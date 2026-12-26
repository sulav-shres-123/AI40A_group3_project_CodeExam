"""Teacher assign-homework form page (US-31)."""
from app.models.question import Question
from app.models.school_class import SchoolClass
from tests.conftest import TEACHER


def _practice_question(teacher_id, title, position):
    return Question.create(
        exam_id=None, author_id=teacher_id, title=title, statement="Solve it.",
        position=position, topic="Arrays", difficulty="Easy")


def test_assign_homework_form_lists_own_classes_and_practice_questions(
        app, client, login, user_id, make_user):
    other_teacher = make_user("teacher")
    with app.app_context():
        teacher_id = user_id(TEACHER)
        own_class = SchoolClass.create("CS204", "A", teacher_id)
        other_class = SchoolClass.create("CS999", "Z", other_teacher)
        question = _practice_question(teacher_id, "Reverse digits", 1)
        class_id = own_class.id
        other_class_id = other_class.id
        question_id = question.id

    login(TEACHER)
    response = client.get("/teacher/homework/new")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert 'id="homeworkForm"' in page
    assert 'id="homeworkTitle"' in page
    assert 'id="homeworkClass"' in page
    assert 'id="homeworkDueAt"' in page
    assert f'<option value="{class_id}">CS204 (A)</option>' in page
    assert f'<option value="{other_class_id}">' not in page
    assert f'id="question-{question_id}"' in page
    assert "Reverse digits" in page
    assert 'id="saveHomework"' in page
    assert "homework_form.js" in page
    assert "homework.css" in page


def test_assign_homework_form_disables_submit_without_classes_or_questions(
        client, login):
    login(TEACHER)
    response = client.get("/teacher/homework/new")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert 'id="homeworkNoClasses"' in page
    assert 'id="homeworkNoQuestions"' in page
    assert 'id="saveHomework" disabled' in page



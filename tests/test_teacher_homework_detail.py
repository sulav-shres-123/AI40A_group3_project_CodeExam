"""Teacher homework attempt-matrix page (US-31)."""
from datetime import datetime

from app.models.homework_assignment import HomeworkAssignment
from app.models.practice_attempt import PracticeAttempt
from app.models.question import Question
from app.models.school_class import SchoolClass
from tests.conftest import TEACHER


def _practice_question(teacher_id, title, position):
    return Question.create(
        exam_id=None, author_id=teacher_id, title=title, statement="Solve it.",
        position=position, topic="Arrays", difficulty="Easy")


def test_homework_detail_renders_attempt_matrix_for_class_students(
        app, client, login, user_id, make_user):
    first_student = make_user("student")
    second_student = make_user("student")
    outsider = make_user("student")
    with app.app_context():
        teacher_id = user_id(TEACHER)
        school_class = SchoolClass.create("CS204", "A", teacher_id)
        school_class.add_student(first_student)
        school_class.add_student(second_student)
        first_question = _practice_question(teacher_id, "First question", 1)
        second_question = _practice_question(teacher_id, "Second question", 2)

        homework = HomeworkAssignment.create(
            teacher_id, school_class.id, "Week 1", datetime(2026, 12, 22, 12, 0))
        homework.set_questions([first_question.id, second_question.id])
        other_homework = HomeworkAssignment.create(
            teacher_id, school_class.id, "Week 2", datetime(2026, 12, 23, 12, 0))
        other_homework.set_questions([first_question.id])

        PracticeAttempt.create(first_student, first_question.id, "print(1)",
                               "completed", 1, 1, homework_id=homework.id)
        PracticeAttempt.create(first_student, second_question.id, "print(2)",
                               "completed", 1, 1, homework_id=other_homework.id)
        PracticeAttempt.create(outsider, first_question.id, "print(1)",
                               "completed", 1, 1, homework_id=homework.id)

        homework_id = homework.id
        first_id = first_student
        first_question_id = first_question.id
        second_question_id = second_question.id

    login(TEACHER)
    response = client.get(f"/teacher/homework/{homework_id}")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "Week 1" in page
    assert "CS204" in page
    assert "Extra student 1" in page
    assert "Extra student 2" in page
    assert "1 of 4" in page
    assert "First question" in page
    assert "Second question" in page
    assert f'data-homework-cell="{first_id}-{first_question_id}"' in page
    assert f'data-homework-cell="{first_id}-{second_question_id}"' in page
    assert f'href="/homework/{homework_id}/edit"' in page
    assert "Edit homework" in page

    first_cell = page.split(f'data-homework-cell="{first_id}-{first_question_id}">', 1)[1].split("</td>", 1)[0]
    second_cell = page.split(f'data-homework-cell="{first_id}-{second_question_id}">', 1)[1].split("</td>", 1)[0]
    assert "Attempted" in first_cell
    assert "Not attempted" in second_cell
    assert "extra3-student@test.local" not in page


def test_homework_detail_rejects_other_teachers_and_missing_homework(
        app, client, login, user_id, make_user):
    other_teacher_id = make_user("teacher")
    with app.app_context():
        other_class = SchoolClass.create("CS999", "Z", other_teacher_id)
        homework = HomeworkAssignment.create(
            other_teacher_id, other_class.id, "Theirs",
            datetime(2026, 12, 22, 12, 0))
        homework_id = homework.id

    login(TEACHER)
    assert client.get(f"/teacher/homework/{homework_id}").status_code == 403
    assert client.get("/teacher/homework/999999").status_code == 404



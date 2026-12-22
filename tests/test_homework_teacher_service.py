"""Teacher homework read-service tests (US-31)."""
from datetime import datetime

from app.models.homework_assignment import HomeworkAssignment
from app.models.question import Question
from app.models.school_class import SchoolClass
from app.services import homework as homework_service
from tests.conftest import TEACHER


def _practice_question(teacher_id, title, position):
    return Question.create(
        exam_id=None, author_id=teacher_id, title=title, statement="Solve it.",
        position=position, topic="Arrays", difficulty="Easy")


def test_teacher_homework_rows_include_class_and_question_counts(
        app, user_id, make_user):
    other_teacher = make_user("teacher")
    with app.app_context():
        teacher_id = user_id(TEACHER)
        own_class = SchoolClass.create("CS204", "A", teacher_id)
        other_class = SchoolClass.create("CS999", "Z", other_teacher)
        first_question = _practice_question(teacher_id, "First", 1)
        second_question = _practice_question(teacher_id, "Second", 2)

        earlier = HomeworkAssignment.create(
            teacher_id, own_class.id, "Earlier homework", datetime(2026, 12, 22, 12, 0))
        earlier.set_questions([first_question.id, second_question.id])

        later = HomeworkAssignment.create(
            teacher_id, own_class.id, "Later homework", datetime(2026, 12, 23, 12, 0))
        later.set_questions([first_question.id])

        other = HomeworkAssignment.create(
            other_teacher, other_class.id, "Other homework", datetime(2026, 12, 24, 12, 0))
        other.set_questions([first_question.id])

        rows = homework_service.teacher_homework_rows(teacher_id)

        assert [row["title"] for row in rows] == ["Later homework", "Earlier homework"]
        assert rows[0]["class_name"] == "CS204"
        assert rows[0]["class_section"] == "A"
        assert rows[0]["question_count"] == 1
        assert rows[1]["question_count"] == 2
        assert "Other homework" not in [row["title"] for row in rows]
        assert all(row["due_at"] is not None for row in rows)

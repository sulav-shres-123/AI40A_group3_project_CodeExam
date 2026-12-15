"""Practice-bank question metadata and filtering (US-30)."""
import pytest

from app.models.exam import Exam
from app.models.question import Question
from tests.conftest import TEACHER


def _question(user_id, **fields):
    values = {
        "exam_id": None,
        "author_id": user_id(TEACHER),
        "title": "Two Sum",
        "statement": "Return the indices of two numbers adding to the target.",
        "position": 1,
    }
    values.update(fields)
    return Question.create(**values)


def test_question_metadata_defaults_to_general_and_medium(app, user_id):
    with app.app_context():
        question = _question(user_id)
        loaded = Question.find_by_id(question.id)
        assert loaded.topic == "General"
        assert loaded.difficulty == "Medium"
        assert loaded.to_dict()["topic"] == "General"
        assert loaded.to_student_dict()["difficulty"] == "Medium"


def test_question_stores_topic_and_difficulty(app, user_id):
    with app.app_context():
        question = _question(user_id, topic="Arrays", difficulty="Hard")
        loaded = Question.find_by_id(question.id)
        assert loaded.topic == "Arrays"
        assert loaded.difficulty == "Hard"
        assert loaded.to_dict()["difficulty"] == "Hard"


def test_question_rejects_unknown_difficulty(app, user_id):
    with app.app_context():
        with pytest.raises(ValueError):
            _question(user_id, difficulty="Impossible")


def test_practice_bank_lists_only_examless_questions(app, user_id):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        arrays_easy = _question(user_id, title="A", topic="Arrays", difficulty="Easy")
        arrays_hard = _question(user_id, title="B", topic="Arrays", difficulty="Hard")
        dp_medium = _question(user_id, title="C", topic="Dynamic Programming",
                              difficulty="Medium")
        exam = Exam.create(teacher_id, "Midterm", 60)
        Question.create(exam_id=exam.id, author_id=teacher_id, title="D", statement="x",
                        topic="Arrays", difficulty="Easy")
        assert [q.id for q in Question.list_practice()] == [
            arrays_easy.id, arrays_hard.id, dp_medium.id]
        assert [q.id for q in Question.list_practice(topic="Arrays")] == [
            arrays_easy.id, arrays_hard.id]
        assert [q.id for q in Question.list_practice(difficulty="Easy")] == [arrays_easy.id]
        assert [q.id for q in Question.list_practice(topic="Arrays", difficulty="Easy")] == [
            arrays_easy.id]
        assert Question.list_practice(topic="Arrays", difficulty="Hard")[
            0].id == arrays_hard.id
        assert Question.list_practice(topic="Graphs") == []
        assert Question.practice_topics() == ["Arrays", "Dynamic Programming"]
        assert Question.count_practice() == 3


def test_practice_bank_rejects_unknown_difficulty_filter():
    with pytest.raises(ValueError):
        Question.list_practice(difficulty="Impossible")

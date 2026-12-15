"""Practice-bank question metadata and filtering (US-30)."""
import pytest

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

"""Practice-bank seed tests (US-30)."""
from database.seed_practice import PRACTICE_QUESTIONS, seed_practice
from app.models.question import Question
from app.models.test_case import TestCase as Case


def test_seed_creates_the_bank_and_is_idempotent(app):
    with app.app_context():
        assert seed_practice() == len(PRACTICE_QUESTIONS)
        assert seed_practice() == 0
        assert Question.count_practice() == len(PRACTICE_QUESTIONS)

        topics = set(Question.practice_topics())
        assert {"Arrays", "Strings", "Dynamic Programming"} <= topics

        question = next(q for q in Question.list_practice() if q.title == "Add Two Numbers")
        tests = Case.all_for_question(question.id)
        assert len(tests) == 2
        assert [test.is_hidden for test in tests] == [False, True]

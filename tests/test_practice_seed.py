"""Practice-bank seed tests (US-30)."""
from database.seed_practice import (OLD_ANSWER_STARTERS, PRACTICE_QUESTIONS,
                                    replace_answer_starters, seed_practice)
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


def test_seeded_starter_code_never_contains_the_answer():
    for item in PRACTICE_QUESTIONS:
        assert item["starter_code"] not in OLD_ANSWER_STARTERS.values(), item["title"]
        # starters read the input and leave a comment; the answer line is the student's job
        assert "#" in item["starter_code"], item["title"]


def test_old_answer_starters_are_replaced_but_teacher_edits_are_kept(app):
    with app.app_context():
        seed_practice()
        db = Question.db()
        with db.transaction():
            db.execute("UPDATE questions SET starter_code = %s WHERE title = %s",
                       (OLD_ANSWER_STARTERS["Add Two Numbers"], "Add Two Numbers"))
            db.execute("UPDATE questions SET starter_code = %s WHERE title = %s",
                       ("# my own starter\n", "Reverse a String"))

        assert replace_answer_starters() == 1
        assert replace_answer_starters() == 0
        by_title = {q.title: q.starter_code for q in Question.list_practice()}
        assert by_title["Add Two Numbers"] == "a, b = map(int, input().split())\n# print the sum\n"
        assert by_title["Reverse a String"] == "# my own starter\n"

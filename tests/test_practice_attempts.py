"""PracticeAttempt model tests (US-30)."""
from datetime import datetime

import pytest

from app.models.practice_attempt import PracticeAttempt
from app.models.question import Question
from app.models.user import User
from tests.conftest import ADMIN, STUDENT, TEACHER


def _question(user_id):
    return Question.create(exam_id=None, author_id=user_id(TEACHER), title="Two Sum",
                           statement="Return the indices.", position=1)


def test_create_uses_the_server_clock_and_keeps_the_code(app, user_id, monkeypatch):
    fixed = datetime(2026, 12, 15, 9, 30, 0)
    monkeypatch.setattr("app.services.clock.now", lambda: fixed)
    with app.app_context():
        question = _question(user_id)
        attempt = PracticeAttempt.create(
            user_id(STUDENT), question.id, "print(1)\n", "completed", 2, 3)
        loaded = PracticeAttempt.find_by_id(attempt.id)
        assert loaded.student_id == user_id(STUDENT)
        assert loaded.question_id == question.id
        assert loaded.code == "print(1)\n"
        assert loaded.status == "completed"
        assert (loaded.tests_passed, loaded.tests_total) == (2, 3)
        assert loaded.attempted_at == fixed
        assert "code" not in loaded.to_dict()


def test_unknown_status_is_rejected(app, user_id):
    with app.app_context():
        question = _question(user_id)
        with pytest.raises(ValueError):
            PracticeAttempt.create(user_id(STUDENT), question.id, "pass", "graded", 1, 1)


def test_attempt_belongs_only_to_its_student(app, user_id):
    with app.app_context():
        question = _question(user_id)
        attempt = PracticeAttempt.create(user_id(STUDENT), question.id, "pass", "completed", 1, 1)
        student = User.find_by_id(user_id(STUDENT))
        other = User.find_by_id(user_id(TEACHER))
        admin = User.find_by_id(user_id(ADMIN))
        assert attempt.is_owned_by(student)
        assert not attempt.is_owned_by(other)
        assert not attempt.is_owned_by(admin)


def test_full_pass_requires_every_test_and_completed_status():
    assert PracticeAttempt.is_full_pass("completed", 2, 2)
    assert not PracticeAttempt.is_full_pass("completed", 1, 2)
    assert not PracticeAttempt.is_full_pass("completed", 0, 0)
    assert not PracticeAttempt.is_full_pass("error", None, 2)
    assert not PracticeAttempt.is_full_pass("error", 2, 2)


def test_solved_count_is_distinct_and_requires_a_full_pass(app, user_id):
    with app.app_context():
        solved = _question(user_id)
        partial = Question.create(exam_id=None, author_id=user_id(TEACHER), title="Partial",
                                  statement="Not yet.", position=2)
        student_id = user_id(STUDENT)
        PracticeAttempt.create(student_id, solved.id, "pass", "completed", 1, 1)
        PracticeAttempt.create(student_id, solved.id, "pass-again", "completed", 1, 1)
        PracticeAttempt.create(student_id, partial.id, "partial", "completed", 1, 2)
        PracticeAttempt.create(student_id, partial.id, "error", "error", None, 2)
        assert PracticeAttempt.solved_count_for_student(student_id) == 1
        assert PracticeAttempt.solved_count_for_student(user_id(TEACHER)) == 0


def test_history_includes_question_details_and_excludes_other_students(app, user_id):
    with app.app_context():
        question = _question(user_id)
        attempt = PracticeAttempt.create(
            user_id(STUDENT), question.id, "pass", "completed", 1, 1,
            attempted_at=datetime(2026, 12, 15, 9, 0))
        PracticeAttempt.create(
            user_id(TEACHER), question.id, "other", "completed", 1, 1,
            attempted_at=datetime(2026, 12, 15, 10, 0))
        history = PracticeAttempt.history_for_student(user_id(STUDENT))
        assert history == [{
            "id": attempt.id,
            "question_id": question.id,
            "question_title": "Two Sum",
            "topic": "General",
            "difficulty": "Medium",
            "status": "completed",
            "tests_passed": 1,
            "tests_total": 1,
            "passed": True,
            "attempted_at": "2026-12-15T09:00:00",
            "code": "pass",
        }]


def test_list_for_student_is_newest_first(app, user_id):
    with app.app_context():
        question = _question(user_id)
        student_id = user_id(STUDENT)
        older = PracticeAttempt.create(
            student_id, question.id, "old", "completed", 0, 1,
            attempted_at=datetime(2026, 12, 15, 8, 0))
        newer = PracticeAttempt.create(
            student_id, question.id, "new", "completed", 1, 1,
            attempted_at=datetime(2026, 12, 15, 9, 0))
        other = PracticeAttempt.create(
            user_id(TEACHER), question.id, "other", "completed", 1, 1,
            attempted_at=datetime(2026, 12, 15, 10, 0))
        assert [row.id for row in PracticeAttempt.list_for_student(student_id)] == [
            newer.id, older.id]
        assert other.id not in {row.id for row in PracticeAttempt.list_for_student(student_id)}

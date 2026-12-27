"""US-34: the discussion_posts model stores server-timed, class-scoped posts."""
from datetime import datetime

import pytest

from app.database import get_db
from app.models.discussion_post import DiscussionPost
from app.models.exam import Exam
from app.models.question import Question
from app.models.school_class import SchoolClass
from tests.conftest import STUDENT, TEACHER

NOW = datetime(2026, 12, 21, 10, 30)


def make_class_and_question(app, user_id):
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    with app.app_context():
        school_class = SchoolClass.create("CS200", "A", teacher)
        school_class.add_student(student)
        exam = Exam.create(teacher, "Midterm", 60, status="draft")
        question = Question.create(exam.id, teacher, "Reverse", "Reverse it.", points=10)
    return school_class.id, question.id, teacher, student


def test_create_uses_the_server_clock_and_trims_the_body(app, user_id, monkeypatch):
    class_id, _, teacher, _ = make_class_and_question(app, user_id)
    monkeypatch.setattr("app.services.clock.now", lambda: NOW)
    with app.app_context():
        post = DiscussionPost.create(class_id, teacher, "  hello class  ")
        assert post.id is not None
        assert post.body == "hello class"
        assert post.question_id is None
        assert post.created_at == NOW
        row = get_db().fetch_one(
            "SELECT body, created_at FROM discussion_posts WHERE id = %s", (post.id,))
        assert row["body"] == "hello class"
        assert row["created_at"] == NOW


def test_list_for_class_returns_oldest_first_with_author_and_question(app, user_id, monkeypatch):
    class_id, question_id, teacher, student = make_class_and_question(app, user_id)
    later = datetime(2026, 12, 21, 11, 0)
    monkeypatch.setattr("app.services.clock.now", lambda: NOW)
    with app.app_context():
        first = DiscussionPost.create(class_id, teacher, "Welcome", question_id)
    monkeypatch.setattr("app.services.clock.now", lambda: later)
    with app.app_context():
        DiscussionPost.create(class_id, student, "Thanks")
        posts = DiscussionPost.list_for_class(class_id)
        assert [post.id for post in posts][0] == first.id
        assert [post.body for post in posts] == ["Welcome", "Thanks"]
        assert [post.author for post in posts] == ["Test Teacher", "Test Student"]
        assert posts[0].question_title == "Reverse"
        assert posts[1].question_id is None
        assert posts[0].to_dict()["created_at"] == NOW.isoformat()
        assert posts[0].to_dict()["question_title"] == "Reverse"


def test_create_refuses_an_empty_or_too_long_body(app, user_id):
    class_id, _, teacher, _ = make_class_and_question(app, user_id)
    with app.app_context():
        with pytest.raises(ValueError):
            DiscussionPost.create(class_id, teacher, "   ")
        with pytest.raises(ValueError):
            DiscussionPost.create(class_id, teacher, "x" * 2001)

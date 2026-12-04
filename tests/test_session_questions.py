"""US-13 (backend): the shared in-exam session check, and the question list and detail for
the exam sidebar. Hidden tests never reach the student; only their count does."""
from datetime import datetime, timedelta

import pytest

from app.database import get_db
from app.models.exam import Exam
from app.models.exam_session import ExamSession
from app.models.question import Question
from app.models.school_class import SchoolClass
from app.services.sessions import SessionRefused, question_status, require_active_session
from tests.conftest import STUDENT, TEACHER

OPENS = datetime(2026, 12, 10, 9, 0)
CLOSES = datetime(2026, 12, 10, 12, 0)
STARTED = OPENS + timedelta(minutes=10)
DEADLINE = STARTED + timedelta(minutes=60)


# ---------- helpers ----------

def set_now(monkeypatch, moment):
    monkeypatch.setattr("app.services.clock.now", lambda: moment)


def run_sql(app, sql, params=()):
    with app.app_context():
        db = get_db()
        with db.transaction():
            return db.execute(sql, params)


def add_session(app, exam_id, student_id, status="active"):
    return run_sql(app, "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at,"
                        " status) VALUES (%s, %s, %s, %s, %s)",
                   (exam_id, student_id, STARTED, DEADLINE, status))


@pytest.fixture
def world(app, user_id, make_user):
    """A published exam assigned to class A (STUDENT and other_student are in it), and an
    active session for STUDENT. Questions are added by the tests that need them."""
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    other_student = make_user("student")
    with app.app_context():
        exam = Exam.create(teacher, "Midterm", 60, opens_at=OPENS, closes_at=CLOSES,
                           status="published")
        class_a = SchoolClass.create("CS200", "A", teacher)
        class_a.add_student(student)
        class_a.add_student(other_student)
        db = get_db()
        with db.transaction():
            db.execute("INSERT INTO exam_classes (exam_id, class_id) VALUES (%s, %s)",
                       (exam.id, class_a.id))
    session = add_session(app, exam.id, student)
    return {"exam": exam.id, "teacher": teacher, "student": student,
            "other_student": other_student, "session": session}


def refusal(app, session_id, student_id):
    """Run require_active_session. Returns (status, message) of the refusal, or None."""
    with app.app_context():
        try:
            require_active_session(session_id, student_id)
        except SessionRefused as refused:
            return refused.status, refused.message
    return None


# ---------- require_active_session ----------

def test_own_active_session_before_the_deadline_is_allowed(app, world, monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    with app.app_context():
        session = require_active_session(world["session"], world["student"])
    assert session.id == world["session"]


def test_missing_session_is_404(app, world, monkeypatch):
    set_now(monkeypatch, STARTED)
    assert refusal(app, 99999, world["student"]) == (404, "Session not found.")


def test_another_students_session_is_403(app, world, monkeypatch):
    set_now(monkeypatch, STARTED)
    assert refusal(app, world["session"], world["other_student"]) == \
        (403, "This isn't your session.")


@pytest.mark.parametrize("status", ["submitted", "expired"])
def test_session_that_is_not_active_is_409(app, world, monkeypatch, status):
    set_now(monkeypatch, STARTED)
    run_sql(app, "UPDATE exam_sessions SET status = %s WHERE id = %s", (status, world["session"]))
    assert refusal(app, world["session"], world["student"]) == \
        (409, "This exam session has ended.")


@pytest.mark.parametrize("moment", [DEADLINE, DEADLINE + timedelta(hours=1)])
def test_at_or_after_the_deadline_is_409_and_status_is_unchanged(app, world, monkeypatch, moment):
    set_now(monkeypatch, moment)
    assert refusal(app, world["session"], world["student"]) == (409, "Time is up.")
    with app.app_context():
        row = get_db().fetch_one("SELECT status FROM exam_sessions WHERE id = %s",
                                 (world["session"],))
    assert row["status"] == "active"      # US-19 changes the status, not this check


def test_one_second_before_the_deadline_is_allowed(app, world, monkeypatch):
    set_now(monkeypatch, DEADLINE - timedelta(seconds=1))
    assert refusal(app, world["session"], world["student"]) is None


# ---------- question_status ----------

def test_question_status_is_not_started_for_now(app, world):
    with app.app_context():
        question = Question.create(world["exam"], world["teacher"], "Q", "Statement")
        session = ExamSession.find_by_id(world["session"])
        assert question_status(session, question) == "not_started"

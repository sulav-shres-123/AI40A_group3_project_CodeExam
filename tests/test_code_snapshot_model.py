"""US-19 (1/4): append-only saved code."""
from datetime import datetime, timedelta

from app.database import get_db
from app.models.code_snapshot import CodeSnapshot
from app.models.exam import Exam
from app.models.question import Question
from app.services import clock
from tests.conftest import STUDENT, TEACHER


def seed(app, user_id):
    """An exam, one question and a session; returns (session_id, question_id)."""
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    with app.app_context():
        exam = Exam.create(teacher, "Snapshot exam", 60, status="published")
        question = Question.create(exam.id, teacher, "Reverse", "Write it backwards.")
        db = get_db()
        with db.transaction():
            session_id = db.execute(
                "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at)"
                " VALUES (%s, %s, %s, %s)",
                (exam.id, student, clock.now(), clock.now() + timedelta(minutes=60)))
    return session_id, question.id


def test_latest_is_the_newest_save(app, user_id):
    session_id, question_id = seed(app, user_id)

    with app.app_context():
        CodeSnapshot.create(session_id, question_id, "first")
        CodeSnapshot.create(session_id, question_id, "second")

        latest = CodeSnapshot.latest_for(session_id, question_id)
        assert latest.code == "second"
        rows = get_db().fetch_one("SELECT COUNT(*) AS n FROM code_snapshots")
        assert rows["n"] == 2          # both saves are kept


def test_none_before_the_first_save(app, user_id):
    session_id, question_id = seed(app, user_id)

    with app.app_context():
        assert CodeSnapshot.latest_for(session_id, question_id) is None


def test_saved_at_comes_from_the_server_clock(app, user_id, monkeypatch):
    session_id, question_id = seed(app, user_id)
    fixed = datetime(2026, 12, 10, 9, 0)
    monkeypatch.setattr("app.services.clock.now", lambda: fixed)

    with app.app_context():
        CodeSnapshot.create(session_id, question_id, "print(1)")

        assert CodeSnapshot.latest_for(session_id, question_id).saved_at == fixed


def test_a_save_survives_a_new_app_context(app, user_id):
    session_id, question_id = seed(app, user_id)

    with app.app_context():
        CodeSnapshot.create(session_id, question_id, "print(2)")

    with app.app_context():
        assert CodeSnapshot.latest_for(session_id, question_id).code == "print(2)"


def test_the_model_is_append_only(app, user_id):
    session_id, question_id = seed(app, user_id)

    with app.app_context():
        snapshot = CodeSnapshot.create(session_id, question_id, "print(3)")

        assert snapshot.to_dict().keys() == {"code", "saved_at"}
        # No update and no delete of its own: snapshots only ever accumulate.
        assert "update" not in CodeSnapshot.__dict__
        assert "delete" not in CodeSnapshot.__dict__

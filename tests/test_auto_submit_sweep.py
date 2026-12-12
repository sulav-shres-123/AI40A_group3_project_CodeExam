"""US-19 (3/4): the sweep that closes an expired session with no browser open."""
from datetime import timedelta

from app.database import get_db
from app.models.code_snapshot import CodeSnapshot
from app.models.exam import Exam
from app.models.exam_session import ExamSession
from app.models.question import Question
from app.services import clock
from tests.conftest import STUDENT, TEACHER
from worker.queue import claim_one
from worker.sweep import finalise_expired


def make_session(app, user_id, *, questions=1, minutes=-1, status="active"):
    """An exam with `questions` questions and one session, deadline `minutes` from now."""
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    with app.app_context():
        exam = Exam.create(teacher, "Auto exam", 60, status="published")
        ids = [Question.create(exam.id, teacher, f"Question {n}", "S").id
               for n in range(questions)]
        db = get_db()
        now = clock.now()
        with db.transaction():
            session_id = db.execute(
                "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at, status)"
                " VALUES (%s, %s, %s, %s, %s)",
                (exam.id, student, now - timedelta(minutes=60),
                 now + timedelta(minutes=minutes), status))
    return session_id, ids


def submissions(app):
    with app.app_context():
        return list(get_db().fetch_all("SELECT * FROM submissions ORDER BY id"))


def test_expired_session_is_closed_and_its_latest_code_queued(app, user_id):
    session_id, (question_id,) = make_session(app, user_id)

    with app.app_context():
        CodeSnapshot.create(session_id, question_id, "old attempt", clock.now())
        CodeSnapshot.create(session_id, question_id, "newest attempt", clock.now())

        assert finalise_expired() == 1

        session = ExamSession.find_by_id(session_id)
        assert session.status == "submitted"
        assert session.submitted_at is not None
        rows = submissions(app)
        assert len(rows) == 1
        assert rows[0]["code"] == "newest attempt"
        assert rows[0]["auto_submitted"] == 1
        assert rows[0]["status"] == "queued"
        assert claim_one() == rows[0]["id"]       # the worker will grade it


def test_a_session_before_its_deadline_is_untouched(app, user_id):
    session_id, (question_id,) = make_session(app, user_id, minutes=60)

    with app.app_context():
        CodeSnapshot.create(session_id, question_id, "still typing", clock.now())

        assert finalise_expired() == 0
        assert ExamSession.find_by_id(session_id).status == "active"
        assert submissions(app) == []


def test_an_already_submitted_session_is_untouched(app, user_id):
    session_id, _ = make_session(app, user_id, status="submitted")

    with app.app_context():
        assert finalise_expired() == 0
        assert ExamSession.find_by_id(session_id).submitted_at is None
        assert submissions(app) == []


def test_two_questions_get_one_row_each(app, user_id):
    session_id, (first, second) = make_session(app, user_id, questions=2)

    with app.app_context():
        CodeSnapshot.create(session_id, first, "code-a", clock.now())
        CodeSnapshot.create(session_id, second, "code-b", clock.now())

        finalise_expired()

        rows = submissions(app)
        assert [(row["question_id"], row["code"]) for row in rows] == [
            (first, "code-a"), (second, "code-b")]


def test_a_real_submission_is_not_replaced(app, user_id):
    session_id, (question_id,) = make_session(app, user_id)

    with app.app_context():
        db = get_db()
        with db.transaction():
            db.execute(
                "INSERT INTO submissions (session_id, question_id, code, submitted_at, status)"
                " VALUES (%s, %s, %s, %s, 'graded')",
                (session_id, question_id, "real submission", clock.now()))
        CodeSnapshot.create(session_id, question_id, "later autosave", clock.now())

        finalise_expired()

        rows = submissions(app)
        assert [(row["code"], row["auto_submitted"]) for row in rows] == [
            ("real submission", 0)]


def test_no_snapshot_queues_nothing(app, user_id):
    session_id, _ = make_session(app, user_id)

    with app.app_context():
        assert finalise_expired() == 1
        assert ExamSession.find_by_id(session_id).status == "submitted"
        assert submissions(app) == []


def test_a_second_sweep_changes_nothing(app, user_id):
    session_id, (question_id,) = make_session(app, user_id)

    with app.app_context():
        CodeSnapshot.create(session_id, question_id, "code", clock.now())
        assert finalise_expired() == 1

        assert finalise_expired() == 0
        assert len(submissions(app)) == 1

"""NFR-02: a whole class pressing Submit together must not block each other in the database."""
from datetime import timedelta

import pytest

from app.database import Database, get_db
from app.models.code_snapshot import CodeSnapshot
from app.models.exam import Exam
from app.models.exam_session import ExamSession
from app.models.question import Question
from app.services import clock
from app.services.auto_submit import finalise_expired
from app.services.submissions import SubmissionError, submit_answers, submit_exam
from tests.conftest import STUDENT, TEACHER

UNMARK_OLD = ("UPDATE submissions SET is_final = 0"
              " WHERE session_id = %s AND question_id = %s AND is_final = 1")
ADD_NEW = ("INSERT INTO submissions (session_id, question_id, code, submitted_at)"
           " VALUES (%s, %s, 'print(1)', %s)")


def test_first_submissions_of_two_sessions_do_not_block_each_other(app, user_id):
    """Submission.create() does these two statements. With MySQL's default isolation level the
    first one locks the empty gap in the index, so the other student's INSERT has to wait, and
    two students waiting for each other is a deadlock (a 500 for one of them)."""
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    with app.app_context():
        now = clock.now()
        pairs = []
        for title in ("First", "Second"):
            exam = Exam.create(teacher, title, 60, status="published")
            question = Question.create(exam.id, teacher, "Q", "Print 1.", points=10)
            session = ExamSession.create(exam.id, student, now, now + timedelta(hours=1))
            pairs.append((session.id, question.id))

        one, two = Database(), Database()          # two requests at the same time
        try:
            for db, pair in zip((one, two), pairs):
                db.execute("SET SESSION innodb_lock_wait_timeout = 1")
                db.execute(UNMARK_OLD, pair)       # nothing to un-mark: a first submission
            with one.transaction():
                one.execute(ADD_NEW, (*pairs[0], now))
            with two.transaction():
                two.execute(ADD_NEW, (*pairs[1], now))
            saved = one.fetch_one("SELECT COUNT(*) AS n FROM submissions")["n"]
        finally:
            one.close()
            two.close()
    assert saved == 2


def test_every_connection_uses_read_committed_and_utc(app):
    with app.app_context():
        db = Database()
        try:
            row = db.fetch_one("SELECT @@transaction_isolation AS level, @@time_zone AS zone")
        finally:
            db.close()
    assert (row["level"], row["zone"]) == ("READ-COMMITTED", "+00:00")


@pytest.mark.parametrize("submit", [submit_exam, submit_answers])
def test_submit_that_loses_the_race_with_the_deadline_saves_nothing(app, user_id, monkeypatch,
                                                                    submit):
    """The request passed its deadline check, then the sweep closed the session first."""
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    with app.app_context():
        now = clock.now()
        exam = Exam.create(teacher, "Race", 60, status="published")
        question = Question.create(exam.id, teacher, "Q", "Print 1.", points=10)
        session = ExamSession.create(exam.id, student, now, now + timedelta(minutes=60))
        CodeSnapshot.create(session.id, question.id, "print('saved')", now)

        with monkeypatch.context() as later:
            later.setattr("app.services.clock.now", lambda: now + timedelta(minutes=61))
            assert finalise_expired() == 1

        with pytest.raises(SubmissionError) as refused:
            submit(session, [{"question_id": question.id, "code": "print('late')"}])
        assert refused.value.status == 409
        rows = get_db().fetch_all("SELECT code, auto_submitted FROM submissions")
        assert [(row["code"], row["auto_submitted"]) for row in rows] == [("print('saved')", 1)]

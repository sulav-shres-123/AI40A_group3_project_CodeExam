"""US-20 (5/6): grading a claimed row. The sandbox is faked here; Judge0 is never called."""
from app.database import get_db
from app.models.exam import Exam
from app.models.question import Question
from app.models.submission import Submission
from app.models.submission_result import SubmissionResult
from app.models.test_case import TestCase as CaseRow
from app.services import clock, sandbox
from tests.conftest import STUDENT, TEACHER
from worker.grading import GRADER_FAULT, NO_TESTS, grade
from worker.queue import claim_one


def seed(app, user_id, points=10, tests=3):
    """A published exam, one question worth `points` with `tests` cases, one queued submission."""
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    with app.app_context():
        exam = Exam.create(teacher, "Grading exam", 60, status="published")
        question = Question.create(exam.id, teacher, "Reverse", "Write it backwards.",
                                   points=points)
        for position in range(tests):
            CaseRow.create(question.id, f"in{position}", f"out{position}",
                               is_hidden=(position == 1))
        db = get_db()
        with db.transaction():
            session_id = db.execute(
                "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at)"
                " VALUES (%s, %s, %s, %s)",
                (exam.id, student, clock.now(), clock.now()))
        return Submission.create_queued(session_id, question.id, "print(1)").id


def fake_run(statuses):
    """Stand-in for sandbox.run_tests giving one status per test, in order."""
    def run(code, tests):
        return [sandbox.TestRunResult(test.id, status, "", "", 5, 1000, None)
                for test, status in zip(tests, statuses)]
    return run


def test_two_of_three_accepted_scores_partially(app, user_id, monkeypatch):
    submission_id = seed(app, user_id)
    monkeypatch.setattr("worker.grading.run_tests",
                        fake_run([sandbox.ACCEPTED, sandbox.WRONG_ANSWER, sandbox.ACCEPTED]))

    with app.app_context():
        assert claim_one() == submission_id
        assert Submission.find_by_id(submission_id).status == "running"   # before grading

        graded = grade(submission_id)

        assert graded.status == "graded"
        assert float(graded.auto_score) == 6.67
        assert (graded.tests_passed, graded.tests_total) == (2, 3)
        assert graded.graded_at is not None
        assert graded.error_message is None

        results = SubmissionResult.for_submission(submission_id)
        assert [(r.position, r.is_hidden) for r in results] == [
            (1, False), (2, True), (3, False)]
        assert [r.status for r in results] == [
            sandbox.ACCEPTED, sandbox.WRONG_ANSWER, sandbox.ACCEPTED]


def test_regrade_rewrites_the_results(app, user_id, monkeypatch):
    submission_id = seed(app, user_id)

    with app.app_context():
        claim_one()
        monkeypatch.setattr("worker.grading.run_tests",
                            fake_run([sandbox.ACCEPTED, sandbox.WRONG_ANSWER,
                                      sandbox.WRONG_ANSWER]))
        grade(submission_id)

        monkeypatch.setattr("worker.grading.run_tests",
                            fake_run([sandbox.ACCEPTED, sandbox.ACCEPTED, sandbox.ACCEPTED]))
        graded = grade(submission_id)

        assert float(graded.auto_score) == 10.0
        assert len(SubmissionResult.for_submission(submission_id)) == 3   # no duplicates


def test_all_wrong_stores_a_real_zero(app, user_id, monkeypatch):
    submission_id = seed(app, user_id)
    monkeypatch.setattr("worker.grading.run_tests",
                        fake_run([sandbox.WRONG_ANSWER, sandbox.WRONG_ANSWER,
                                  sandbox.WRONG_ANSWER]))

    with app.app_context():
        claim_one()
        graded = grade(submission_id)

        assert graded.status == "graded"
        assert graded.auto_score is not None
        assert float(graded.auto_score) == 0.0
        assert (graded.tests_passed, graded.tests_total) == (0, 3)


def test_one_internal_error_is_not_scored(app, user_id, monkeypatch, audit_rows):
    submission_id = seed(app, user_id)
    monkeypatch.setattr("worker.grading.run_tests",
                        fake_run([sandbox.ACCEPTED, sandbox.INTERNAL_ERROR, sandbox.ACCEPTED]))

    with app.app_context():
        claim_one()
        after = grade(submission_id)

        assert after.status == "queued"          # retried, not closed
        assert after.claimed_at is None
        assert after.attempts == 1
        assert after.auto_score is None
        assert (after.tests_passed, after.tests_total) == (None, None)
        assert after.error_message is None
        assert SubmissionResult.for_submission(submission_id) == []

    # A retry is not a fault worth reporting yet.
    assert [row for row in audit_rows() if row["action"] == "grading_internal_error"] == []


def test_internal_error_after_retries_is_flagged_and_unscored(app, user_id, monkeypatch,
                                                             audit_rows):
    submission_id = seed(app, user_id)
    app.config["WORKER_MAX_ATTEMPTS"] = 2
    monkeypatch.setattr("worker.grading.run_tests",
                        fake_run([sandbox.ACCEPTED, sandbox.INTERNAL_ERROR, sandbox.ACCEPTED]))

    with app.app_context():
        claim_one()
        assert grade(submission_id).status == "queued"

        assert claim_one() == submission_id      # last allowed try
        after = grade(submission_id)

        assert after.status == "error"
        assert after.auto_score is None          # a system fault is never stored as 0
        assert (after.tests_passed, after.tests_total) == (None, None)
        assert after.error_message == GRADER_FAULT
        assert after.attempts == 2
        assert SubmissionResult.for_submission(submission_id) == []
        assert claim_one() is None               # nothing left to retry

    flags = [row for row in audit_rows() if row["action"] == "grading_internal_error"]
    assert len(flags) == 1
    assert flags[0]["actor_id"] is None          # the worker, not a user
    assert (flags[0]["target_type"], flags[0]["target_id"]) == ("submission", submission_id)
    assert flags[0]["details"] == {"attempts": 2}


def test_internal_error_then_success_grades_normally(app, user_id, monkeypatch):
    submission_id = seed(app, user_id)
    monkeypatch.setattr("worker.grading.run_tests",
                        fake_run([sandbox.INTERNAL_ERROR, sandbox.ACCEPTED, sandbox.ACCEPTED]))

    with app.app_context():
        claim_one()
        assert grade(submission_id).status == "queued"

        assert claim_one() == submission_id      # claimed again for the retry
        monkeypatch.setattr("worker.grading.run_tests",
                            fake_run([sandbox.ACCEPTED, sandbox.ACCEPTED, sandbox.ACCEPTED]))
        graded = grade(submission_id)

        assert graded.status == "graded"
        assert float(graded.auto_score) == 10.0
        assert (graded.tests_passed, graded.tests_total) == (3, 3)
        assert graded.attempts == 2
        assert [r.status for r in SubmissionResult.for_submission(submission_id)] == [
            sandbox.ACCEPTED, sandbox.ACCEPTED, sandbox.ACCEPTED]


def test_mixed_run_with_internal_error_is_requeued_not_partially_scored(app, user_id, monkeypatch):
    submission_id = seed(app, user_id)
    monkeypatch.setattr("worker.grading.run_tests",
                        fake_run([sandbox.ACCEPTED, sandbox.INTERNAL_ERROR,
                                  sandbox.WRONG_ANSWER]))

    with app.app_context():
        claim_one()
        after = grade(submission_id)

        assert after.status == "queued"
        assert after.auto_score is None                 # never a partial score or 0
        assert (after.tests_passed, after.tests_total) == (None, None)
        assert SubmissionResult.for_submission(submission_id) == []


def test_question_without_tests_is_an_error(app, user_id, monkeypatch):
    submission_id = seed(app, user_id, tests=0)
    calls = []
    monkeypatch.setattr("worker.grading.run_tests",
                        lambda code, tests: calls.append(code) or [])

    with app.app_context():
        claim_one()
        graded = grade(submission_id)

        assert graded.status == "error"
        assert graded.auto_score is None
        assert graded.error_message == NO_TESTS
        assert calls == []          # the sandbox was never asked to run anything

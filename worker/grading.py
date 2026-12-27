"""Grade one claimed submission (US-20): run its code against every test, keep one result
row per test, then score it. Exam answers are graded only here. Sample tests, practice and homework
use the same sandbox from a web request (app/services/sandbox.py).
"""
from flask import current_app

from app.models.audit_log import AuditLog
from app.models.question import Question
from app.models.submission import Submission
from app.models.submission_result import SubmissionResult
from app.models.test_case import TestCase
from app.services import clock
from app.services.judge0_client import Judge0Unavailable
from app.services.sandbox import ACCEPTED, INTERNAL_ERROR, TestCase as SandboxCase, run_tests
from app.services.scoring import partial_score
from worker.queue import fail, requeue

NO_TESTS = "This question has no tests."
GRADER_FAULT = "The grader hit a problem; this submission was not scored."
TOO_MANY_ATTEMPTS = "The grader was unavailable too many times."


def _close(submission_id, *, status, auto_score, tests_passed, tests_total, message):
    db = Submission.db()
    with db.transaction():
        db.execute(
            "UPDATE submissions SET status = %s, auto_score = %s, tests_passed = %s,"
            " tests_total = %s, graded_at = %s, error_message = %s WHERE id = %s",
            (status, auto_score, tests_passed, tests_total, clock.now(), message, submission_id))
    return Submission.find_by_id(submission_id)


def grade(submission_id):
    """Grade a claimed submission and return the updated row (or None if it is gone).

    Regrading is safe: the old result rows are deleted first, so a submission always has
    exactly one row per test. A system fault never becomes a score of 0.
    """
    submission = Submission.find_by_id(submission_id)
    if submission is None:
        return None
    question = Question.find_by_id(submission.question_id)
    tests = TestCase.all_for_question(submission.question_id)
    if not tests:
        return _close(submission.id, status="error", auto_score=None, tests_passed=None,
                      tests_total=None, message=NO_TESTS)

    try:
        results = run_tests(submission.code, [
            SandboxCase(id=test.id, stdin=test.stdin, expected_output=test.expected_stdout)
            for test in tests])
    except Judge0Unavailable:
        # A Judge0 outage is not the student's fault: try again until the attempts run out.
        if submission.attempts >= current_app.config["WORKER_MAX_ATTEMPTS"]:
            fail(submission.id, TOO_MANY_ATTEMPTS)
        else:
            requeue(submission.id)
        return Submission.find_by_id(submission.id)

    if any(result.status == INTERNAL_ERROR for result in results):
        # A grader fault is not the student's fault: retry like a Judge0 outage.
        if submission.attempts >= current_app.config["WORKER_MAX_ATTEMPTS"]:
            fail(submission.id, GRADER_FAULT)
            # Flag it for the teachers; the score stays NULL, never 0.
            AuditLog.write(None, "grading_internal_error", "submission", submission.id,
                           {"attempts": submission.attempts})
        else:
            requeue(submission.id)
        return Submission.find_by_id(submission.id)

    passed = sum(1 for result in results if result.status == ACCEPTED)
    total = len(results)
    score = partial_score(question.points, passed, total)

    db = Submission.db()
    with db.transaction():
        db.execute("DELETE FROM submission_results WHERE submission_id = %s", (submission.id,))
        for position, (test, result) in enumerate(zip(tests, results), start=1):
            SubmissionResult.create(submission.id, test, position, result)
        db.execute(
            "UPDATE submissions SET status = 'graded', auto_score = %s, tests_passed = %s,"
            " tests_total = %s, graded_at = %s, error_message = NULL WHERE id = %s",
            (score, passed, total, clock.now(), submission.id))
    return Submission.find_by_id(submission.id)

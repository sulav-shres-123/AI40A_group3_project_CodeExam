"""Build one results matrix for an exam: assigned students x questions with effective scores."""
from app.models.exam_session import ExamSession
from app.models.grade_override import GradeOverride
from app.models.question import Question
from app.models.submission import Submission


def score_text(status, auto_score, manual_score, points):
    """The score shown in a list: the teacher's override first (US-24), then the automatic
    score once it is graded. An ungraded answer has no score yet, which is not a zero."""
    if manual_score is not None:
        score = manual_score
    elif status == "graded" and auto_score is not None:
        score = auto_score
    else:
        return "—"
    return f"{float(score):g} / {float(points or 0):g}"


# After this long in the queue the page stops saying "in progress": usually the grading
# worker is not running. The submission itself is safe and is graded once it runs.
SLOW_QUEUE_MINUTES = 10
STATUS_LABELS = {"queued": "Grading in progress", "running": "Grading in progress",
                 "graded": "Graded", "error": "Grading failed"}


def attempt_label(session_status, auto_submitted=False):
    """One word for where a student is with an exam, shared by results pages and the CSV."""
    if session_status is None:
        return "Not started"
    if session_status == "active":
        return "In progress"
    return "Submitted when time ran out" if auto_submitted else "Submitted"


def status_label(status, submitted_at, now):
    """The grading status shown in submission lists."""
    if (status == "queued" and submitted_at is not None
            and (now - submitted_at).total_seconds() > SLOW_QUEUE_MINUTES * 60):
        return "Waiting to be graded (saved, grading is delayed)"
    return STATUS_LABELS.get(status, status)


def build_results(exam):
    """One row per assigned student, one cell per question, plus the effective total.

    A cell uses the latest final submission's auto_score, unless a GradeOverride exists for
    that submission: then the manual_score wins and the cell is marked overridden. The
    original auto_score stays available on the cell for the review page.
    """
    questions = Question.list_for_exam(exam.id)
    students = ExamSession.list_students_for_exam(exam.id)
    submissions = Submission.list_final_for_exam(exam.id)
    by_pair = {}
    for submission in submissions:
        by_pair[(submission.session_id, submission.question_id)] = submission
    overrides = GradeOverride.for_submissions(
        submission.id for submission in by_pair.values())

    rows = []
    for student in students:
        session_id = student["session_id"]
        cells = []
        total = 0.0
        auto_submitted = False
        for question in questions:
            submission = (by_pair.get((session_id, question.id))
                          if session_id is not None else None)
            auto_score = (float(submission.auto_score)
                          if submission is not None and submission.auto_score is not None
                          else None)
            override = overrides.get(submission.id) if submission is not None else None
            if override is not None:
                score = float(override.manual_score)
                overridden = True
            else:
                score = auto_score
                overridden = False
            if score is not None:
                total += score
            if submission is not None and submission.auto_submitted:
                auto_submitted = True
            cells.append({
                "question_id": question.id,
                "position": question.position,
                "title": question.title,
                "score": score,
                "auto_score": auto_score,
                "overridden": overridden,
                "override": override,
                "submission_id": submission.id if submission is not None else None,
                "status": submission.status if submission is not None else None,
            })
        rows.append({
            "student_id": student["student_id"],
            "name": student["name"],
            "email": student["email"],
            "session_id": session_id,
            "session_status": student["status"],
            "cells": cells,
            "total": round(total, 2),
            # The deadline passed and the server sent the saved code (US-19).
            "auto_submitted": auto_submitted,
        })
    return {
        "questions": questions,
        "rows": rows,
        "total_points": round(sum(float(question.points) for question in questions), 2),
    }


def is_blank_answer(code, starter_code):
    """True when the code sent is empty or still the question's starter code: the student
    did not write an answer, so it is not counted as one."""
    return (code or "").strip() == (starter_code or "").strip()


def build_student_result(exam, session):
    """One student's own finished exam: the whole exam's score and, per question, the tests
    passed, each test's status, the teacher's comment and the code that was sent.

    The score is for the whole exam only (no per-question points). Hidden tests carry their
    status alone; their input, expected output and the student's output for them never leave
    the server. The total shows once every answer is graded: an answer still being graded is
    never counted as zero.
    """
    from app.models.submission_result import SubmissionResult
    from app.models.test_case import TestCase

    questions = Question.list_for_exam(exam.id)
    finals = {}
    for submission in Submission.list_for_session(session.id):
        if submission.is_final:
            finals[submission.question_id] = submission
    overrides = GradeOverride.for_submissions(s.id for s in finals.values())

    items = []
    total = 0.0
    waiting = 0
    retrying = False
    auto_submitted = False
    for question in questions:
        submission = finals.get(question.id)
        override = overrides.get(submission.id) if submission is not None else None
        blank = submission is None or is_blank_answer(submission.code, question.starter_code)
        tests = []
        state = "none"
        if submission is not None:
            auto_submitted = auto_submitted or submission.auto_submitted
            samples = {test.id: test for test in TestCase.visible_for_question(question.id)}
            for result in SubmissionResult.for_submission(submission.id):
                test = {"position": result.position, "is_hidden": result.is_hidden,
                        "status": result.status, "time_ms": result.time_ms}
                sample = None if result.is_hidden else samples.get(result.test_case_id)
                if sample is not None:
                    test.update(stdin=sample.stdin, expected=sample.expected_stdout,
                                stdout=result.stdout)
                tests.append(test)
            if override is not None:
                total += float(override.manual_score)
                state = "graded"
            elif submission.status == "graded" and submission.auto_score is not None:
                total += float(submission.auto_score)
                state = "graded"
            else:
                waiting += 1
                state = "retrying" if submission.status == "error" else "grading"
                retrying = retrying or submission.status == "error"
        items.append({
            "position": question.position,
            "title": question.title,
            "answered": not blank,
            "code": submission.code if submission is not None else "",
            "state": state,
            "tests_passed": submission.tests_passed if submission is not None else None,
            "tests_total": submission.tests_total if submission is not None else None,
            "tests": tests,
            "overridden": override is not None,
            "comment": (override.comment or "").strip() if override is not None else "",
        })

    total_points = sum(float(question.points or 0) for question in questions)
    return {
        "questions": items,
        "answered": sum(1 for item in items if item["answered"]),
        "waiting": waiting,
        "retrying": retrying,
        "auto_submitted": auto_submitted,
        "score_text": None if waiting else f"{round(total, 2):g} / {total_points:g}",
        "overridden": any(item["overridden"] for item in items),
    }

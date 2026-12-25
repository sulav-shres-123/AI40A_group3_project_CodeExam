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
        })
    return {
        "questions": questions,
        "rows": rows,
        "total_points": round(sum(float(question.points) for question in questions), 2),
    }

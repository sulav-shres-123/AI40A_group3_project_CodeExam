"""Build one results matrix for an exam: assigned students x questions with effective scores."""
from app.models.exam_session import ExamSession
from app.models.grade_override import GradeOverride
from app.models.question import Question
from app.models.submission import Submission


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
            "cells": cells,
            "total": round(total, 2),
        })
    return {
        "questions": questions,
        "rows": rows,
        "total_points": round(sum(float(question.points) for question in questions), 2),
    }

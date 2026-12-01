"""Can this student see this exam? One shared check for every student-facing exam route.

Used by US-08 (403 rule), US-12 (instructions and start) and US-13 (questions).
"""
from flask import abort, request

from app.controllers.api.helpers import error
from app.services import clock

NOT_FOUND = "Exam not found."
NOT_ASSIGNED = "This exam isn't assigned to any of your classes."
NOT_OPEN = "This exam hasn't opened yet"


def _refuse(message, status):
    """Stop the request. /api/ routes get our JSON error, pages get the normal error page
    (the same split as app/auth.py)."""
    if request.path.startswith("/api/"):
        response, status = error(message, status=status)
        response.status_code = status
        abort(response)
    abort(status)


def check_student_access(exam, student_id, *, need_open=False):
    """Return the exam if the student may see it; otherwise stop the request.

    - 404 if the exam doesn't exist or isn't published (students never see drafts)
    - 403 if the student isn't in any class assigned to the exam
    - 403 if need_open is True and the exam's opens_at is still in the future (server clock)
    """
    if exam is None or exam.status != "published":
        _refuse(NOT_FOUND, 404)
    if not exam.is_assigned_to_student(student_id):
        _refuse(NOT_ASSIGNED, 403)
    if need_open and exam.opens_at is not None and clock.now() < exam.opens_at:
        _refuse(NOT_OPEN, 403)
    return exam

"""JSON endpoint for the submission queue (US-20): queue a submission.

Only a row is written here; the worker runs and grades it, so Flask never executes code.
"""
from flask import g, jsonify, request

from app.controllers.api.helpers import error, parse_number
from app.models.exam_session import ExamSession
from app.models.question import Question
from app.models.submission import Submission
from app.models.submission_result import SubmissionResult
from app.models.test_case import TestCase
from app.services.sessions import (SessionRefused, lock_active_session,
                                   require_active_session)

MAX_CODE_CHARS = 20000


class SubmissionsApiController:
    def create(self):
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            payload = {}

        session_id, message = parse_number(payload.get("session_id"), "session_id", integer=True)
        if message:
            return error(message, fields={"session_id": message})
        question_id, message = parse_number(payload.get("question_id"), "question_id",
                                           integer=True)
        if message:
            return error(message, fields={"question_id": message})

        code = payload.get("code")
        if not isinstance(code, str) or not code.strip():
            return error("code is required.", fields={"code": "code is required."})
        if len(code) > MAX_CODE_CHARS:
            return error(f"code must be at most {MAX_CODE_CHARS} characters.",
                         fields={"code": f"code must be at most {MAX_CODE_CHARS} characters."})

        try:
            session = require_active_session(session_id, g.user.id)
        except SessionRefused as refused:
            return error(refused.message, status=refused.status)

        question = Question.find_by_id(question_id)
        if question is None or question.exam_id != session.exam_id:
            return error("Question not found.", status=404)
        if Submission.find_open_for(session.id, question.id) is not None:
            return error("A submission for this question is already being graded.", status=409)
        if not TestCase.all_for_question(question.id):
            return error("This question has no tests yet.", status=409)

        db = Submission.db()
        try:
            with db.transaction():
                lock_active_session(db, session.id)
                submission = Submission.create_queued(session.id, question.id, code)
        except SessionRefused as refused:
            return error(refused.message, status=refused.status)
        return jsonify({"submission_id": submission.id, "status": submission.status}), 202

    def get(self, submission_id):
        """The student's own submission, readable even after the deadline (polling continues)."""
        submission = Submission.find_by_id(submission_id)
        if submission is None:
            return error("Submission not found.", status=404)
        session = ExamSession.find_by_id(submission.session_id)
        if session is None or session.student_id != g.user.id:
            return error("This isn't your submission.", status=403)
        body = submission.to_student_dict()
        question = Question.find_by_id(submission.question_id)
        # The workspace needs the full mark to show "7.5 / 10" next to the score (US-22).
        body["max_points"] = float(question.points) if question is not None else 0.0
        body["results"] = [
            {"position": result.position, "is_hidden": result.is_hidden, "status": result.status}
            for result in SubmissionResult.for_submission(submission.id)
        ]
        return jsonify(body)

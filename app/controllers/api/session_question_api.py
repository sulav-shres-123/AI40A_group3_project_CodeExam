"""JSON endpoints for the exam sidebar (US-13 backend): the questions in my session, and one
question's content.

Every endpoint starts with require_active_session (own, active session, before the deadline).
Only Question.to_student_dict() is ever returned here, never the teacher to_dict(), so
hidden tests never reach the student; only their count does.
"""
from flask import g, jsonify

from app.controllers.api.helpers import error
from app.models.question import Question
from app.services.sessions import SessionRefused, question_status, require_active_session


class SessionQuestionApiController:
    def list_questions(self, session_id):
        """[{id, number, title, points, status}] in position order, number = 1..N."""
        try:
            session = require_active_session(session_id, g.user.id)
        except SessionRefused as refused:
            return error(refused.message, status=refused.status)
        items = [
            {
                "id": question.id,
                "number": number,
                "title": question.title,
                "points": float(question.points),
                "status": question_status(session, question),
            }
            for number, question in enumerate(Question.list_for_exam(session.exam_id), start=1)
        ]
        return jsonify(items)

    def get_question(self, session_id, question_id):
        """One question, student view only (statement, starter code, sample tests and the
        number of hidden tests)."""
        try:
            session = require_active_session(session_id, g.user.id)
        except SessionRefused as refused:
            return error(refused.message, status=refused.status)
        question = Question.find_by_id(question_id)
        if question is None or question.exam_id != session.exam_id:
            return error("Question not found.", status=404)
        return jsonify(question.to_student_dict())

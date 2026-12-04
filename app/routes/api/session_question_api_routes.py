"""JSON routes for the questions in a student's exam session (US-13). Students only."""
from flask import Blueprint

from app.auth import role_required
from app.controllers.api.session_question_api import SessionQuestionApiController


class SessionQuestionApiRoutes:
    def __init__(self):
        self.bp = Blueprint("session_question_api", __name__, url_prefix="/api")
        self.controller = SessionQuestionApiController()

    def register(self):
        only_students = role_required("student")
        self.bp.add_url_rule("/sessions/<int:session_id>/questions", "list_questions",
                             only_students(self.controller.list_questions))
        self.bp.add_url_rule("/sessions/<int:session_id>/questions/<int:question_id>",
                             "get_question", only_students(self.controller.get_question))
        return self.bp

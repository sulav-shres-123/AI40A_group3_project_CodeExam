"""JSON routes for the questions in a student's exam session (US-13). Students only."""
from app.controllers.api.session_question_api import SessionQuestionApiController
from app.routes.base_routes import BaseRoutes

STUDENTS = ("student",)


class SessionQuestionApiRoutes(BaseRoutes):
    NAME = "session_question_api"
    URL_PREFIX = "/api"
    CONTROLLER = SessionQuestionApiController

    def register(self):
        c = self.controller
        self.add("/sessions/<int:session_id>/questions", "list_questions", c.list_questions,
                 roles=STUDENTS)
        self.add("/sessions/<int:session_id>/questions/<int:question_id>", "get_question",
                 c.get_question, roles=STUDENTS)
        self.add("/sessions/<int:session_id>/questions/<int:question_id>/code", "save_code",
                 c.save_code, roles=STUDENTS, methods=["PUT"])
        return self.bp

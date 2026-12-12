"""JSON routes for saving answers (US-18). Students only."""
from app.controllers.api.session_submission_api import SessionSubmissionApiController
from app.routes.base_routes import BaseRoutes

STUDENTS = ("student",)


class SessionSubmissionApiRoutes(BaseRoutes):
    NAME = "session_submission_api"
    URL_PREFIX = "/api"
    CONTROLLER = SessionSubmissionApiController

    def register(self):
        c = self.controller
        self.add("/sessions/<int:session_id>/answers", "save_answer", c.save_answer,
                 roles=STUDENTS, methods=["POST"])
        self.add("/sessions/<int:session_id>/submit", "submit_exam", c.submit,
                 roles=STUDENTS, methods=["POST"])
        return self.bp

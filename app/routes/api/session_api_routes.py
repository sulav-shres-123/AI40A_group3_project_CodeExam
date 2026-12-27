"""JSON routes for teacher session controls (US-09 per-student time extension)."""
from app.controllers.api.session_api import SessionApiController
from app.routes.base_routes import BaseRoutes

TEACHERS = ("teacher",)


class SessionApiRoutes(BaseRoutes):
    NAME = "session_api"
    URL_PREFIX = "/api"
    CONTROLLER = SessionApiController

    def register(self):
        self.add("/exams/<int:exam_id>/sessions", "list_exam_sessions",
                 self.controller.list_for_exam, roles=TEACHERS, methods=["GET"])
        self.add("/sessions/<int:session_id>/extension", "extend_session",
                 self.controller.extend, roles=TEACHERS, methods=["POST"])
        self.add("/exams/<int:exam_id>/students/<int:student_id>/extra-time",
                 "plan_extra_time", self.controller.plan, roles=TEACHERS, methods=["POST"])
        return self.bp

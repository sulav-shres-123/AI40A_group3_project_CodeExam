"""JSON routes for students' exams and sessions (US-12). Students only."""
from flask import Blueprint

from app.auth import role_required
from app.controllers.api.student_exam_api import StudentExamApiController


class StudentExamApiRoutes:
    def __init__(self):
        self.bp = Blueprint("student_exam_api", __name__, url_prefix="/api")
        self.controller = StudentExamApiController()

    def register(self):
        only_students = role_required("student")
        self.bp.add_url_rule("/student/exams", "list_exams",
                             only_students(self.controller.list_exams))
        self.bp.add_url_rule("/exams/<int:exam_id>/instructions", "instructions",
                             only_students(self.controller.instructions))
        self.bp.add_url_rule("/exams/<int:exam_id>/start", "start_exam",
                             only_students(self.controller.start), methods=["POST"])
        self.bp.add_url_rule("/sessions/<int:session_id>", "get_session",
                             only_students(self.controller.get_session))
        return self.bp

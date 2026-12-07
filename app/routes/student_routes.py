"""URLs for student pages → StudentController. Only students can open them."""
from flask import Blueprint

from app.auth import role_required
from app.controllers.student_controller import StudentController


class StudentRoutes:
    def __init__(self):
        self.bp = Blueprint("student", __name__)
        self.controller = StudentController()

    def register(self):
        only_students = role_required("student")
        self.bp.add_url_rule("/student/dashboard", "dashboard", only_students(self.controller.dashboard))
        self.bp.add_url_rule("/student/exams", "exams", only_students(self.controller.exams))
        self.bp.add_url_rule("/student/exam-workspace", "exam_workspace", only_students(self.controller.exam_workspace))
        self.bp.add_url_rule("/student/sessions/<int:session_id>/workspace", "exam_workspace_session",
                             only_students(self.controller.exam_workspace_session))
        self.bp.add_url_rule("/student/exams/<int:exam_id>/instructions", "exam_instructions",
                             only_students(self.controller.exam_instructions))
        self.bp.add_url_rule("/api/student/overview", "overview", only_students(self.controller.overview))
        return self.bp

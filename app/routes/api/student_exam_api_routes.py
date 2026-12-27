"""JSON routes for students' exams and sessions (US-12). Students only."""
from app.controllers.api.student_exam_api import StudentExamApiController
from app.routes.base_routes import BaseRoutes

STUDENTS = ("student",)


class StudentExamApiRoutes(BaseRoutes):
    NAME = "student_exam_api"
    URL_PREFIX = "/api"
    CONTROLLER = StudentExamApiController

    def register(self):
        c = self.controller
        self.add("/student/exams", "list_exams", c.list_exams, roles=STUDENTS)
        self.add("/exams/<int:exam_id>/instructions", "instructions", c.instructions,
                 roles=STUDENTS)
        self.add("/exams/<int:exam_id>/start", "start_exam", c.start, roles=STUDENTS,
                 methods=["POST"])
        self.add("/sessions/<int:session_id>", "get_session", c.get_session, roles=STUDENTS)
        self.add("/sessions/<int:session_id>/resume", "resume_session", c.resume,
                 roles=STUDENTS)
        return self.bp

"""URLs for teacher pages → TeacherController. Only teachers can open them."""
from app.controllers.teacher_controller import TeacherController
from app.routes.base_routes import BaseRoutes


class TeacherRoutes(BaseRoutes):
    NAME = "teacher"
    CONTROLLER = TeacherController

    def register(self):
        self.add("/teacher/dashboard", "dashboard", self.controller.dashboard,
                 roles=("teacher",))
        self.add("/teacher/practice", "practice_bank", self.controller.practice_bank,
                 roles=("teacher",))
        self.add("/teacher/dashboard/extension", "dashboard_extension",
                 self.controller.dashboard_extension, roles=("teacher",))
        self.add("/teacher/question-bank", "question_bank",
                 self.controller.question_bank, roles=("teacher",))
        self.add("/teacher/grading", "grading",
                 self.controller.grading, roles=("teacher",))
        self.add("/teacher/classes", "classes",
                 self.controller.classes, roles=("teacher",))
        self.add("/teacher/exams/<int:exam_id>/monitor", "exam_monitor",
                 self.controller.exam_monitor, roles=("teacher", "admin"))
        return self.bp

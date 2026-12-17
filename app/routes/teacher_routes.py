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
        return self.bp

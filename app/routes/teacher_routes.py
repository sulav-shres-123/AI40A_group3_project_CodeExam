"""URLs for teacher pages → TeacherController. Only teachers can open them."""
from flask import Blueprint

from app.auth import role_required
from app.controllers.teacher_controller import TeacherController


class TeacherRoutes:
    def __init__(self):
        self.bp = Blueprint("teacher", __name__)
        self.controller = TeacherController()

    def register(self):
        self.bp.add_url_rule("/teacher/dashboard", "dashboard",
                             role_required("teacher")(self.controller.dashboard))
        return self.bp

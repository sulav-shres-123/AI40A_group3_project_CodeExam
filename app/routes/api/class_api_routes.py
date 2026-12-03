"""JSON routes for classes and class membership (US-29)."""
from flask import Blueprint

from app.auth import admin_required, role_required
from app.controllers.api.class_api import ClassApiController


class ClassApiRoutes:
    def __init__(self):
        self.bp = Blueprint("class_api", __name__, url_prefix="/api")
        self.controller = ClassApiController()
        self.teachers_and_admins = role_required("teacher", "admin")

    def register(self):
        c = self.controller
        self.bp.add_url_rule("/classes", "list_classes",
                             self.teachers_and_admins(c.list_classes), methods=["GET"])
        self.bp.add_url_rule("/classes", "create_class",
                             admin_required(c.create), methods=["POST"])
        self.bp.add_url_rule("/classes/<int:class_id>", "get_class",
                             self.teachers_and_admins(c.get_class), methods=["GET"])
        self.bp.add_url_rule("/classes/<int:class_id>", "delete_class",
                             admin_required(c.delete), methods=["DELETE"])
        self.bp.add_url_rule("/classes/<int:class_id>/students", "add_student",
                             admin_required(c.add_student), methods=["POST"])
        self.bp.add_url_rule("/classes/<int:class_id>/students/<int:student_id>",
                             "remove_student", admin_required(c.remove_student),
                             methods=["DELETE"])
        self.bp.add_url_rule("/classes/<int:class_id>/students/<int:student_id>/move",
                             "move_student", admin_required(c.move_student), methods=["POST"])
        # US-07: a teacher (their own class) or an admin imports a roster CSV.
        self.bp.add_url_rule("/classes/<int:class_id>/roster", "upload_roster",
                             self.teachers_and_admins(c.upload_roster), methods=["POST"])
        return self.bp

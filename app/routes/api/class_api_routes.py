"""JSON routes for classes and class membership (US-29)."""
from app.controllers.api.class_api import ClassApiController
from app.routes.base_routes import BaseRoutes

ADMINS = ("admin",)
TEACHERS_AND_ADMINS = ("teacher", "admin")


class ClassApiRoutes(BaseRoutes):
    NAME = "class_api"
    URL_PREFIX = "/api"
    CONTROLLER = ClassApiController

    def register(self):
        c = self.controller
        self.add("/classes", "list_classes", c.list_classes, roles=TEACHERS_AND_ADMINS,
                 methods=["GET"])
        self.add("/classes", "create_class", c.create, roles=ADMINS, methods=["POST"])
        self.add("/classes/<int:class_id>", "get_class", c.get_class,
                 roles=TEACHERS_AND_ADMINS, methods=["GET"])
        self.add("/classes/<int:class_id>", "delete_class", c.delete, roles=ADMINS,
                 methods=["DELETE"])
        self.add("/classes/<int:class_id>/students", "add_student", c.add_student,
                 roles=ADMINS, methods=["POST"])
        self.add("/classes/<int:class_id>/students/<int:student_id>", "remove_student",
                 c.remove_student, roles=ADMINS, methods=["DELETE"])
        self.add("/classes/<int:class_id>/students/<int:student_id>/move", "move_student",
                 c.move_student, roles=ADMINS, methods=["POST"])
        self.add("/classes/<int:class_id>/roster", "upload_roster", c.upload_roster,
                 roles=ADMINS, methods=["POST"])
        return self.bp

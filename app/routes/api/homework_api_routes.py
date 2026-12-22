"""JSON routes for homework (US-59). Students only."""
from app.controllers.api.homework_api import HomeworkApiController
from app.routes.base_routes import BaseRoutes

STUDENTS = ("student",)


class HomeworkApiRoutes(BaseRoutes):
    NAME = "homework_api"
    URL_PREFIX = "/api"
    CONTROLLER = HomeworkApiController

    def register(self):
        c = self.controller
        self.add("/homework", "list_homework", c.list_homework, roles=STUDENTS)
        self.add("/homework/<int:homework_id>", "get_homework", c.get_homework,
                 roles=STUDENTS)
        self.add("/homework/<int:homework_id>/draft", "save_draft", c.save_draft,
                 roles=STUDENTS, methods=["PUT", "PATCH"])
        self.add("/homework/<int:homework_id>/code", "save_code", c.save_draft,
                 roles=STUDENTS, methods=["PUT"])
        self.add("/homework/<int:homework_id>/attempt", "create_attempt", c.create_attempt,
                 roles=STUDENTS, methods=["POST"])
        return self.bp

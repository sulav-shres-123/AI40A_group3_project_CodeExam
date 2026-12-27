"""JSON routes for exams (US-02, US-03, US-08, US-10)."""
from app.controllers.api.exam_api import ExamApiController
from app.routes.base_routes import BaseRoutes

TEACHERS = ("teacher",)


class ExamApiRoutes(BaseRoutes):
    NAME = "exam_api"
    URL_PREFIX = "/api"
    CONTROLLER = ExamApiController

    def register(self):
        c = self.controller
        self.add("/exams", "list_exams", c.list_exams, roles=("teacher", "admin"),
                 methods=["GET"])
        self.add("/exams", "create_exam", c.create, roles=TEACHERS, methods=["POST"])
        self.add("/exams/<int:exam_id>", "get_exam", c.show, roles=TEACHERS, methods=["GET"])
        self.add("/exams/<int:exam_id>", "update_exam", c.update, roles=TEACHERS,
                 methods=["PATCH"])
        self.add("/exams/<int:exam_id>", "delete_exam", c.delete, roles=TEACHERS,
                 methods=["DELETE"])
        self.add("/exams/<int:exam_id>/archive", "archive_exam", c.archive, roles=TEACHERS,
                 methods=["POST"])
        self.add("/exams/<int:exam_id>/unarchive", "unarchive_exam", c.unarchive,
                 roles=TEACHERS, methods=["POST"])
        self.add("/exams/<int:exam_id>/classes", "set_exam_classes", c.set_classes,
                 roles=TEACHERS, methods=["PUT"])
        self.add("/exams/<int:exam_id>/publish-check", "exam_publish_check", c.publish_check,
                 roles=TEACHERS, methods=["GET"])
        self.add("/exams/<int:exam_id>/publish", "publish_exam", c.publish, roles=TEACHERS,
                 methods=["POST"])
        self.add("/exams/<int:exam_id>/unpublish", "unpublish_exam", c.unpublish,
                 roles=TEACHERS, methods=["POST"])
        return self.bp

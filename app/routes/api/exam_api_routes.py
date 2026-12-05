"""JSON routes for exams (US-02, US-03)."""
from flask import Blueprint

from app.auth import role_required
from app.controllers.api.exam_api import ExamApiController


class ExamApiRoutes:
    def __init__(self):
        self.bp = Blueprint("exam_api", __name__, url_prefix="/api")
        self.controller = ExamApiController()

    def register(self):
        self.bp.add_url_rule("/exams", "list_exams",
                             role_required("teacher", "admin")(self.controller.list_exams),
                             methods=["GET"])
        self.bp.add_url_rule("/exams", "create_exam",
                             role_required("teacher")(self.controller.create),
                             methods=["POST"])
        self.bp.add_url_rule("/exams/<int:exam_id>", "get_exam",
                             role_required("teacher")(self.controller.show),
                             methods=["GET"])
        self.bp.add_url_rule("/exams/<int:exam_id>", "update_exam",
                             role_required("teacher")(self.controller.update),
                             methods=["PATCH"])
        self.bp.add_url_rule("/exams/<int:exam_id>", "delete_exam",
                             role_required("teacher")(self.controller.delete),
                             methods=["DELETE"])
        self.bp.add_url_rule("/exams/<int:exam_id>/archive", "archive_exam",
                             role_required("teacher")(self.controller.archive),
                             methods=["POST"])
        self.bp.add_url_rule("/exams/<int:exam_id>/unarchive", "unarchive_exam",
                             role_required("teacher")(self.controller.unarchive),
                             methods=["POST"])
        self.bp.add_url_rule("/exams/<int:exam_id>/classes", "set_exam_classes",
                             role_required("teacher")(self.controller.set_classes),
                             methods=["PUT"])
        self.bp.add_url_rule("/exams/<int:exam_id>/publish-check", "exam_publish_check",
                             role_required("teacher")(self.controller.publish_check),
                             methods=["GET"])
        self.bp.add_url_rule("/exams/<int:exam_id>/publish", "publish_exam",
                             role_required("teacher")(self.controller.publish),
                             methods=["POST"])
        self.bp.add_url_rule("/exams/<int:exam_id>/unpublish", "unpublish_exam",
                             role_required("teacher")(self.controller.unpublish),
                             methods=["POST"])
        return self.bp

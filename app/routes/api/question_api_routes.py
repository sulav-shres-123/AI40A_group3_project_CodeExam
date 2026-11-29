"""JSON routes for questions (US-04)."""
from flask import Blueprint

from app.auth import role_required
from app.controllers.api.question_api import QuestionApiController


class QuestionApiRoutes:
    def __init__(self):
        self.bp = Blueprint("question_api", __name__, url_prefix="/api")
        self.controller = QuestionApiController()
        self.only_teachers = role_required("teacher")

    def register(self):
        self.bp.add_url_rule("/exams/<int:exam_id>/questions", "create_question",
                             self.only_teachers(self.controller.create), methods=["POST"])
        self.bp.add_url_rule("/questions/<int:question_id>", "update_question",
                             self.only_teachers(self.controller.update), methods=["PATCH", "PUT"])
        self.bp.add_url_rule("/questions/<int:question_id>", "delete_question",
                             self.only_teachers(self.controller.delete), methods=["DELETE"])
        return self.bp

"""JSON routes for test cases (US-05)."""
from flask import Blueprint

from app.auth import role_required
from app.controllers.api.test_case_api import TestCaseApiController


class TestCaseApiRoutes:
    def __init__(self):
        self.bp = Blueprint("test_case_api", __name__, url_prefix="/api")
        self.controller = TestCaseApiController()
        self.only_teachers = role_required("teacher")

    def register(self):
        self.bp.add_url_rule("/questions/<int:question_id>/tests", "list_tests",
                             self.only_teachers(self.controller.list), methods=["GET"])
        self.bp.add_url_rule("/questions/<int:question_id>/tests", "create_test",
                             self.only_teachers(self.controller.create), methods=["POST"])
        self.bp.add_url_rule("/tests/<int:test_id>", "update_test",
                             self.only_teachers(self.controller.update), methods=["PATCH", "PUT"])
        self.bp.add_url_rule("/tests/<int:test_id>", "delete_test",
                             self.only_teachers(self.controller.delete), methods=["DELETE"])
        return self.bp

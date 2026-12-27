"""JSON routes for test cases (US-05)."""
from app.controllers.api.test_case_api import TestCaseApiController
from app.routes.base_routes import BaseRoutes

TEACHERS = ("teacher",)


class TestCaseApiRoutes(BaseRoutes):
    NAME = "test_case_api"
    URL_PREFIX = "/api"
    CONTROLLER = TestCaseApiController

    def register(self):
        c = self.controller
        self.add("/questions/<int:question_id>/tests", "list_tests", c.list, roles=TEACHERS,
                 methods=["GET"])
        self.add("/questions/<int:question_id>/tests", "create_test", c.create, roles=TEACHERS,
                 methods=["POST"])
        self.add("/tests/<int:test_id>", "update_test", c.update, roles=TEACHERS,
                 methods=["PATCH", "PUT"])
        self.add("/tests/<int:test_id>", "delete_test", c.delete, roles=TEACHERS,
                 methods=["DELETE"])
        return self.bp

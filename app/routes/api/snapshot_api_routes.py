"""JSON routes for saved code (US-19). Students only."""
from app.controllers.api.snapshot_api import SnapshotApiController
from app.routes.base_routes import BaseRoutes

STUDENTS = ("student",)


class SnapshotApiRoutes(BaseRoutes):
    NAME = "snapshot_api"
    URL_PREFIX = "/api"
    CONTROLLER = SnapshotApiController

    def register(self):
        c = self.controller
        rule = "/sessions/<int:session_id>/questions/<int:question_id>/code"
        self.add(rule, "save", c.save, roles=STUDENTS, methods=["PUT"])
        self.add(rule, "get", c.get, roles=STUDENTS)
        return self.bp

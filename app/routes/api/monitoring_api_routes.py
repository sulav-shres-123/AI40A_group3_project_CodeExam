"""JSON routes for live exam monitoring and student integrity events (US-27)."""
from app.controllers.api.monitoring_api import MonitoringApiController
from app.routes.base_routes import BaseRoutes

MONITORS = ("teacher", "admin")
STUDENTS = ("student",)


class MonitoringApiRoutes(BaseRoutes):
    NAME = "monitoring_api"
    URL_PREFIX = "/api"
    CONTROLLER = MonitoringApiController

    def register(self):
        c = self.controller
        self.add("/exams/<int:exam_id>/monitor", "exam_monitor", c.exam_monitor,
                 roles=MONITORS, methods=["GET"])
        self.add("/sessions/<int:session_id>/events", "record_event", c.record_event,
                 roles=STUDENTS, methods=["POST"])
        return self.bp

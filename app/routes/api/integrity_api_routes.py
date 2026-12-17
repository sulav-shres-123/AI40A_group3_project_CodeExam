"""JSON route for workspace integrity events (US-17). Students only."""
from app.controllers.api.integrity_api import IntegrityApiController
from app.routes.base_routes import BaseRoutes


class IntegrityApiRoutes(BaseRoutes):
    NAME = "integrity_api"
    URL_PREFIX = "/api"
    CONTROLLER = IntegrityApiController

    def register(self):
        self.add("/sessions/<int:session_id>/events", "record_event",
                 self.controller.record, roles=("student",), methods=["POST"])
        return self.bp

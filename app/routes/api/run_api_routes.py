"""JSON route that runs student code in Judge0 (US-21). Students only."""
from app.controllers.api.run_api import RunApiController
from app.routes.base_routes import BaseRoutes


class RunApiRoutes(BaseRoutes):
    NAME = "run_api"
    URL_PREFIX = "/api"
    CONTROLLER = RunApiController

    def register(self):
        self.add("/student/run", "run_code", self.controller.run, roles=("student",),
                 methods=["POST"])
        return self.bp

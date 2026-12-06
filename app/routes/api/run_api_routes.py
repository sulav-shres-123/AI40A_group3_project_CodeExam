"""JSON route that runs student code in Judge0 (US-21). Students only."""
from flask import Blueprint

from app.auth import role_required
from app.controllers.api.run_api import RunApiController


class RunApiRoutes:
    def __init__(self):
        self.bp = Blueprint("run_api", __name__, url_prefix="/api")
        self.controller = RunApiController()
        self.only_students = role_required("student")

    def register(self):
        self.bp.add_url_rule("/student/run", "run_code",
                             self.only_students(self.controller.run), methods=["POST"])
        return self.bp

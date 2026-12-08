"""JSON routes for the submission queue (US-20). Students only."""
from flask import Blueprint

from app.auth import role_required
from app.controllers.api.submissions_api import SubmissionsApiController


class SubmissionsApiRoutes:
    def __init__(self):
        self.bp = Blueprint("submissions_api", __name__, url_prefix="/api")
        self.controller = SubmissionsApiController()

    def register(self):
        only_students = role_required("student")
        self.bp.add_url_rule("/submissions", "create", only_students(self.controller.create),
                             methods=["POST"])
        self.bp.add_url_rule("/submissions/<int:submission_id>", "get",
                             only_students(self.controller.get))
        return self.bp

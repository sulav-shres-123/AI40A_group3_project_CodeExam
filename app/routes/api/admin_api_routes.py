"""JSON routes for admins: users, roles and the audit log (US-29)."""
from flask import Blueprint

from app.auth import admin_required
from app.controllers.api.admin_api import AdminApiController


class AdminApiRoutes:
    def __init__(self):
        self.bp = Blueprint("admin_api", __name__, url_prefix="/api/admin")
        self.controller = AdminApiController()

    def register(self):
        self.bp.add_url_rule("/users", "list_users",
                             admin_required(self.controller.list_users), methods=["GET"])
        self.bp.add_url_rule("/users", "create_user",
                             admin_required(self.controller.create_user), methods=["POST"])
        self.bp.add_url_rule("/users/<int:user_id>", "update_user",
                             admin_required(self.controller.update_user), methods=["PATCH"])
        self.bp.add_url_rule("/users/<int:user_id>/reset-password", "reset_password",
                             admin_required(self.controller.reset_password), methods=["POST"])
        self.bp.add_url_rule("/audit-log", "audit_log",
                             admin_required(self.controller.audit_log), methods=["GET"])
        return self.bp

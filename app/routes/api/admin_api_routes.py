"""JSON routes for admins: users, roles and the audit log (US-29)."""
from app.controllers.api.admin_api import AdminApiController
from app.routes.base_routes import BaseRoutes

ADMINS = ("admin",)


class AdminApiRoutes(BaseRoutes):
    NAME = "admin_api"
    URL_PREFIX = "/api/admin"
    CONTROLLER = AdminApiController

    def register(self):
        c = self.controller
        self.add("/users", "list_users", c.list_users, roles=ADMINS, methods=["GET"])
        self.add("/users", "create_user", c.create_user, roles=ADMINS, methods=["POST"])
        self.add("/users/<int:user_id>", "update_user", c.update_user, roles=ADMINS,
                 methods=["PATCH"])
        self.add("/users/<int:user_id>/reset-password", "reset_password", c.reset_password,
                 roles=ADMINS, methods=["POST"])
        self.add("/audit-log", "audit_log", c.audit_log, roles=ADMINS, methods=["GET"])
        return self.bp

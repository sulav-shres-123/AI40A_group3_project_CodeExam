"""URLs for admin pages → AdminController. Only admins can open them (US-29)."""
from app.controllers.admin_controller import AdminController
from app.routes.base_routes import BaseRoutes

ADMINS = ("admin",)


class AdminRoutes(BaseRoutes):
    NAME = "admin"
    CONTROLLER = AdminController

    def register(self):
        c = self.controller
        self.add("/admin/dashboard", "dashboard", c.dashboard, roles=ADMINS)
        self.add("/admin/users", "users", c.users, roles=ADMINS)
        self.add("/admin/classes", "classes", c.classes, roles=ADMINS)
        self.add("/admin/roster", "roster", c.roster, roles=ADMINS)
        self.add("/admin/audit", "audit", c.audit_log_page, roles=ADMINS)
        return self.bp

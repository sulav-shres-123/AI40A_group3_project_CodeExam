"""URLs for admin pages → AdminController. Only admins can open them (US-29)."""
from flask import Blueprint

from app.auth import admin_required
from app.controllers.admin_controller import AdminController


class AdminRoutes:
    def __init__(self):
        self.bp = Blueprint("admin", __name__)
        self.controller = AdminController()

    def register(self):
        self.bp.add_url_rule("/admin/users", "users", admin_required(self.controller.users))
        self.bp.add_url_rule("/admin/classes", "classes",
                             admin_required(self.controller.classes))
        self.bp.add_url_rule("/admin/roster", "roster", admin_required(self.controller.roster))
        return self.bp

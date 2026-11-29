"""URLs for admin pages → AdminController. Only admins can open them."""
from flask import Blueprint

from app.auth import admin_required
from app.controllers.admin_controller import AdminController


class AdminRoutes:
    def __init__(self):
        self.bp = Blueprint("admin", __name__)
        self.controller = AdminController()

    def register(self):
        self.bp.add_url_rule("/admin/sandbox", "sandbox", admin_required(self.controller.sandbox_check),
                             methods=["GET", "POST"])
        return self.bp

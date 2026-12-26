"""URLs for login and logout → AuthController methods."""
from app.controllers.auth_controller import AuthController
from app.routes.base_routes import BaseRoutes


class AuthRoutes(BaseRoutes):
    NAME = "auth"
    CONTROLLER = AuthController

    def register(self):
        c = self.controller
        self.add("/login", "login", c.login, methods=["GET", "POST"])
        self.add("/logout", "logout", c.logout, login=True, methods=["POST"])
        self.add("/account/password", "change_password", c.change_password, login=True,
                 methods=["GET", "POST"])
        self.add("/account/photo", "profile_photo", c.profile_photo, login=True,
                 methods=["GET", "POST"])
        self.add("/account/privacy", "privacy_acknowledgement",
                 c.privacy_acknowledgement, login=True, methods=["GET", "POST"])
        self.add("/account/data", "personal_data", c.personal_data, login=True,
                 methods=["GET", "POST"])
        self.add("/account/data/export.json", "personal_data_export",
                 c.personal_data_export, login=True, methods=["GET"])
        # There is deliberately no /register: only admins create accounts (changed 1 Dec).
        return self.bp

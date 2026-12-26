"""Home, privacy, accessibility and avatar URLs → MainController. All public except avatars."""
from app.controllers.main_controller import MainController
from app.routes.base_routes import BaseRoutes


class MainRoutes(BaseRoutes):
    NAME = "main"
    CONTROLLER = MainController

    def register(self):
        self.add("/", "home", self.controller.home)
        self.add("/privacy", "privacy", self.controller.privacy)
        self.add("/accessibility", "accessibility", self.controller.accessibility)
        self.add("/avatars/<int:user_id>.svg", "avatar", self.controller.avatar, login=True)
        return self.bp

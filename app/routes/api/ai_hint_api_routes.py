"""JSON route for the AI hint assistant (US-35). Students only, practice and homework only.

Kept under /api/ai/ on purpose: no AI route may live under /api/exams/ or /api/sessions/.
"""
from app.controllers.api.ai_hint_api import AiHintApiController
from app.routes.base_routes import BaseRoutes

STUDENTS = ("student",)


class AiHintApiRoutes(BaseRoutes):
    NAME = "ai_hint_api"
    URL_PREFIX = "/api/ai"
    CONTROLLER = AiHintApiController

    def register(self):
        c = self.controller
        self.add("/hint", "hint", c.hint, roles=STUDENTS, methods=["POST"])
        return self.bp

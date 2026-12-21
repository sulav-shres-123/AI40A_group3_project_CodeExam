"""JSON routes for class discussion boards (US-34). Students and teachers only."""
from app.controllers.api.discussion_api import DiscussionApiController
from app.routes.base_routes import BaseRoutes

STUDENTS_AND_TEACHERS = ("student", "teacher")


class DiscussionApiRoutes(BaseRoutes):
    NAME = "discussion_api"
    URL_PREFIX = "/api"
    CONTROLLER = DiscussionApiController

    def register(self):
        c = self.controller
        self.add("/classes/<int:class_id>/discussion", "list_posts", c.list_posts,
                 roles=STUDENTS_AND_TEACHERS, methods=["GET"])
        self.add("/classes/<int:class_id>/discussion", "create_post", c.create_post,
                 roles=STUDENTS_AND_TEACHERS, methods=["POST"])
        return self.bp

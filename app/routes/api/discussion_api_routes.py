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
        self.add("/discussion/posts/<int:post_id>", "edit_post", c.edit_post,
                 roles=STUDENTS_AND_TEACHERS, methods=["PATCH"])
        self.add("/discussion/posts/<int:post_id>", "delete_post", c.delete_post,
                 roles=STUDENTS_AND_TEACHERS, methods=["DELETE"])
        return self.bp

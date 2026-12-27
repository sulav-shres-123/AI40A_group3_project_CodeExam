"""JSON routes for questions (US-04)."""
from app.controllers.api.question_api import QuestionApiController
from app.routes.base_routes import BaseRoutes

TEACHERS = ("teacher",)


class QuestionApiRoutes(BaseRoutes):
    NAME = "question_api"
    URL_PREFIX = "/api"
    CONTROLLER = QuestionApiController

    def register(self):
        c = self.controller
        self.add("/exams/<int:exam_id>/questions", "create_question", c.create, roles=TEACHERS,
                 methods=["POST"])
        self.add("/teacher/practice/questions", "list_practice", c.list_practice,
                 roles=TEACHERS, methods=["GET"])
        self.add("/teacher/practice/questions", "create_practice", c.create_practice,
                 roles=TEACHERS, methods=["POST"])
        self.add("/teacher/practice/sets", "list_practice_sets", c.list_practice_sets,
                 roles=TEACHERS, methods=["GET"])
        self.add("/teacher/practice/sets", "create_practice_set", c.create_practice_set,
                 roles=TEACHERS, methods=["POST"])
        self.add("/teacher/practice/questions/<int:question_id>", "update_practice",
                 c.update_practice, roles=TEACHERS, methods=["PUT"])
        self.add("/teacher/practice/questions/<int:question_id>", "delete_practice",
                 c.delete_practice, roles=TEACHERS, methods=["DELETE"])
        self.add("/teacher/practice/sets/<int:set_id>", "update_practice_set",
                 c.update_practice_set, roles=TEACHERS, methods=["PUT"])
        self.add("/teacher/practice/sets/<int:set_id>", "delete_practice_set",
                 c.delete_practice_set, roles=TEACHERS, methods=["DELETE"])
        self.add("/exams/<int:exam_id>/questions/copy", "copy_question", c.copy_into_exam,
                 roles=TEACHERS, methods=["POST"])
        self.add("/questions/<int:question_id>", "update_question", c.update, roles=TEACHERS,
                 methods=["PATCH", "PUT"])
        self.add("/questions/<int:question_id>", "delete_question", c.delete, roles=TEACHERS,
                 methods=["DELETE"])
        return self.bp

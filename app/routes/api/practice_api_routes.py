"""JSON routes for the practice bank (US-30). Students only."""
from app.controllers.api.practice_api import PracticeApiController
from app.routes.base_routes import BaseRoutes

STUDENTS = ("student",)


class PracticeApiRoutes(BaseRoutes):
    NAME = "practice_api"
    URL_PREFIX = "/api"
    CONTROLLER = PracticeApiController

    def register(self):
        c = self.controller
        self.add("/practice/questions", "list_questions", c.list_questions, roles=STUDENTS)
        self.add("/practice/sets", "list_sets", c.list_sets, roles=STUDENTS)
        self.add("/practice/sets/<int:set_id>", "get_set", c.get_set, roles=STUDENTS)
        self.add("/practice/history", "history", c.history, roles=STUDENTS)
        self.add("/practice/questions/<int:question_id>", "get_question", c.get_question,
                 roles=STUDENTS)
        self.add("/practice/questions/<int:question_id>/attempts", "create_attempt",
                 c.create_attempt, roles=STUDENTS, methods=["POST"])
        return self.bp

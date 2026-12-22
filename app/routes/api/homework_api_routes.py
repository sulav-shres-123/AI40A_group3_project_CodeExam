<<<<<<< HEAD
"""JSON routes for homework (US-59). Students only."""
=======
"""JSON routes for homework (US-31/US-32)."""
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36
from app.controllers.api.homework_api import HomeworkApiController
from app.routes.base_routes import BaseRoutes

STUDENTS = ("student",)
<<<<<<< HEAD
=======
TEACHERS = ("teacher",)
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36


class HomeworkApiRoutes(BaseRoutes):
    NAME = "homework_api"
    URL_PREFIX = "/api"
    CONTROLLER = HomeworkApiController

    def register(self):
        c = self.controller
<<<<<<< HEAD
        self.add("/homework", "list_homework", c.list_homework, roles=STUDENTS)
        self.add("/homework/<int:homework_id>", "get_homework", c.get_homework,
                 roles=STUDENTS)
        self.add("/homework/<int:homework_id>/draft", "save_draft", c.save_draft,
                 roles=STUDENTS, methods=["PUT", "PATCH"])
        self.add("/homework/<int:homework_id>/code", "save_code", c.save_draft,
                 roles=STUDENTS, methods=["PUT"])
        self.add("/homework/<int:homework_id>/attempt", "create_attempt", c.create_attempt,
                 roles=STUDENTS, methods=["POST"])
=======
        self.add("/homework", "list_homework", c.list_for_student, roles=STUDENTS,
                 methods=["GET"])
        self.add("/homework/<int:homework_id>", "get_homework", c.detail,
                 roles=STUDENTS, methods=["GET"])
        self.add("/homework/<int:homework_id>/questions/<int:question_id>",
                 "get_homework_question", c.question_detail, roles=STUDENTS,
                 methods=["GET"])
        for suffix, endpoint in (("/code", "save_homework_code"),
                                 ("/save", "save_homework"),
                                 ("/draft", "save_homework_draft")):
            self.add(f"/homework/<int:homework_id>{suffix}", endpoint, c.save_code,
                     roles=STUDENTS, methods=["POST", "PUT"])
            self.add(f"/homework/<int:homework_id>/questions/<int:question_id>{suffix}",
                     f"{endpoint}_question", c.save_code, roles=STUDENTS,
                     methods=["POST", "PUT"])
        self.add("/homework/<int:homework_id>/attempt", "create_homework_attempt",
                 c.create_attempt, roles=STUDENTS, methods=["POST"])
        self.add("/homework/<int:homework_id>/questions/<int:question_id>/attempt",
                 "create_homework_question_attempt", c.create_attempt, roles=STUDENTS,
                 methods=["POST"])
        self.add("/homework/<int:homework_id>/attempts", "list_homework_attempts",
                 c.attempts, roles=STUDENTS, methods=["GET"])

        # Teacher assignment endpoints (US-31), kept in the same homework blueprint.
        self.add("/teacher/homework", "list_teacher_homework", c.list_for_teacher,
                 roles=TEACHERS, methods=["GET"])
        self.add("/teacher/homework", "create_teacher_homework", c.create_for_teacher,
                 roles=TEACHERS, methods=["POST"])
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36
        return self.bp

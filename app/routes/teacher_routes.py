"""URLs for teacher pages → TeacherController. Only teachers and admins can open them."""
from app.controllers.teacher_controller import TeacherController
from app.routes.base_routes import BaseRoutes


class TeacherRoutes(BaseRoutes):
    NAME = "teacher"
    CONTROLLER = TeacherController

    def register(self):
        self.add("/teacher/dashboard", "dashboard", self.controller.dashboard,
                 roles=("teacher",))
        self.add("/teacher/practice", "practice_bank", self.controller.practice_bank,
                 roles=("teacher",))
        self.add("/teacher/practice/moderation", "practice_moderation",
                 self.controller.practice_moderation, roles=("teacher",))
        self.add("/teacher/practice/moderation/<int:question_id>", "moderate_question",
                 self.controller.moderate_question, roles=("teacher",), methods=["POST"])
        self.add("/homework/new", "homework_new", self.controller.homework_new,
                 roles=("teacher",), methods=["GET", "POST"])
        self.add("/homework/<int:homework_id>/edit", "homework_edit",
                 self.controller.homework_edit, roles=("teacher",), methods=["GET", "POST"])
        self.add("/teacher/homework", "homework_list", self.controller.homework_list,
                 roles=("teacher",))
        self.add("/teacher/homework/new", "assign_homework",
                 self.controller.assign_homework, roles=("teacher",))
        self.add("/teacher/homework/<int:homework_id>", "homework_detail",
                 self.controller.homework_detail, roles=("teacher",))
        self.add("/teacher/dashboard/extension", "dashboard_extension",
                 self.controller.dashboard_extension, roles=("teacher",))
        self.add("/teacher/question-bank", "question_bank",
                 self.controller.question_bank, roles=("teacher",))
        self.add("/teacher/grading", "grading",
                 self.controller.grading, roles=("teacher",))
        self.add("/teacher/grading/sessions/<int:session_id>", "grade_attempt",
                 self.controller.grade_attempt, roles=("teacher",))
        self.add("/teacher/classes", "classes",
                 self.controller.classes, roles=("teacher",))
        self.add("/teacher/exams/<int:exam_id>/monitor", "exam_monitor",
                 self.controller.exam_monitor, roles=("teacher", "admin"))
        self.add("/teacher/exams/<int:exam_id>/results", "exam_results",
                 self.controller.exam_results, roles=("teacher", "admin"))
        self.add("/teacher/exams/<int:exam_id>/export.csv", "exam_results_export",
                 self.controller.exam_results_export, roles=("teacher", "admin"))
        self.add("/teacher/submissions/<int:submission_id>", "submission_review",
                 self.controller.submission_review, roles=("teacher", "admin"))
        self.add("/teacher/submissions/<int:submission_id>/override",
                 "override_submission_score", self.controller.override_submission_score,
                 roles=("teacher", "admin"), methods=["POST"])
        self.add("/teacher/exams/<int:exam_id>/similarity", "exam_similarity",
                 self.controller.exam_similarity, roles=("teacher", "admin"))
        self.add("/teacher/exams/<int:exam_id>/similarity/toggle",
                 "toggle_exam_similarity", self.controller.toggle_exam_similarity,
                 roles=("teacher", "admin"), methods=["POST"])
        self.add("/teacher/exams/<int:exam_id>/similarity/refresh",
                 "refresh_exam_similarity", self.controller.refresh_exam_similarity,
                 roles=("teacher", "admin"), methods=["POST"])
        self.add("/teacher/exams/<int:exam_id>/similarity/questions/<int:question_id>",
                 "toggle_question_similarity",
                 self.controller.toggle_question_similarity,
                 roles=("teacher", "admin"), methods=["POST"])
        self.add("/teacher/similarity-pairs/<int:pair_id>", "similarity_pair",
                 self.controller.similarity_pair, roles=("teacher", "admin"))
        self.add("/teacher/similarity-pairs/<int:pair_id>/review",
                 "review_similarity_pair", self.controller.review_similarity_pair,
                 roles=("teacher", "admin"), methods=["POST"])
        return self.bp

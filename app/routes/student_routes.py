"""URLs for student pages → StudentController. Only students can open them."""
from app.controllers.student_controller import StudentController
from app.routes.base_routes import BaseRoutes

STUDENTS = ("student",)


class StudentRoutes(BaseRoutes):
    NAME = "student"
    CONTROLLER = StudentController

    def register(self):
        c = self.controller
        self.add("/student/dashboard", "dashboard", c.dashboard, roles=STUDENTS)
        self.add("/student/exams", "exams", c.exams, roles=STUDENTS)
        self.add("/practice", "practice_bank", c.practice_bank, roles=STUDENTS)
        self.add("/practice/new", "practice_new", c.practice_new, roles=STUDENTS,
                 methods=["GET", "POST"])
        self.add("/practice/history", "practice_history", c.practice_history, roles=STUDENTS)
        self.add("/practice/sets/<int:set_id>", "practice_set", c.practice_set,
                 roles=STUDENTS)
        self.add("/practice/<int:question_id>", "practice_attempt", c.practice_attempt,
                 roles=STUDENTS)
        self.add("/homework/<int:homework_id>", "homework", c.homework, roles=STUDENTS)
        self.add("/student/classes", "classes", c.classes, roles=STUDENTS)
        self.add("/student/practice", "practice", c.practice, roles=STUDENTS)
        self.add("/student/submissions", "submissions", c.submissions, roles=STUDENTS)
        self.add("/student/discussion", "discussion", c.discussion, roles=STUDENTS)
        self.add("/student/exam-workspace", "exam_workspace", c.exam_workspace, roles=STUDENTS)
        self.add("/student/sessions/<int:session_id>/workspace", "exam_workspace_session",
                 c.exam_workspace_session, roles=STUDENTS)
        self.add("/student/exams/<int:exam_id>/instructions", "exam_instructions",
                 c.exam_instructions, roles=STUDENTS)
        self.add("/student/exams/<int:exam_id>/result", "exam_result", c.exam_result,
                 roles=STUDENTS)
        self.add("/api/student/overview", "overview", c.overview, roles=STUDENTS)
        return self.bp

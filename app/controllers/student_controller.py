"""Student pages, and the small JSON endpoint the student dashboard reads."""
from flask import g, jsonify, redirect, url_for

from app.controllers.base_controller import BaseController


class StudentController(BaseController):
    def dashboard(self):
        return self.render("student/dashboard.html")

    def exam_workspace(self):
        return self.render("student/exam_workspace.html")

    def exam_instructions(self, exam_id):
        """Bare instructions page (US-12). The frontend team replaces the look later.
        Opening it never starts the exam: only POST /api/exams/<id>/start does."""
        from app.controllers.api.student_exam_api import instructions_for
        from app.models.exam import Exam
        from app.services.exam_access import check_student_access

        exam = check_student_access(Exam.find_by_id(exam_id), g.user.id)
        return self.render("student/exam_instructions.html", exam_id=exam.id,
                           info=instructions_for(exam, g.user.id))

    def overview(self):
        # Shape expected by static/js/student_dashboard.js.
        # Real numbers come later: classes (US-29), exams (US-12), practice (US-30).
        return jsonify(
            student={"name": g.user.name},
            courses=[],
            upcomingExams=[],
            practice={"solved": 0, "total": 0},
        )

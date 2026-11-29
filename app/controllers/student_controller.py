"""Student pages, and the small JSON endpoint the student dashboard reads."""
from flask import g, jsonify

from app.controllers.base_controller import BaseController


class StudentController(BaseController):
    def dashboard(self):
        return self.render("student/dashboard.html")

    def overview(self):
        # Shape expected by static/js/student_dashboard.js.
        # Real numbers come later: classes (US-29), exams (US-12), practice (US-30).
        return jsonify(
            student={"name": g.user.name},
            courses=[],
            upcomingExams=[],
            practice={"solved": 0, "total": 0},
        )

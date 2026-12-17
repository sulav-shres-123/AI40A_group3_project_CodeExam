"""Teacher pages. The dashboard's exam list is browser-only for now; it is saved to MySQL from US-02."""
from flask import abort

from app.controllers.base_controller import BaseController
from app.models.exam import Exam


class TeacherController(BaseController):
    def dashboard(self):
        return self.render("teacher/dashboard.html", extension_page=False)

    def dashboard_extension(self):
        return self.render("teacher/dashboard.html", extension_page=True)

    def exam_monitor(self, exam_id):
        """Live progress and integrity signals for one exam (US-27)."""
        exam = Exam.find_by_id(exam_id)
        if exam is None:
            abort(404)
        if not exam.is_owned_by(self.current_user):
            abort(403)
        return self.render("teacher/live_monitor.html", exam=exam)

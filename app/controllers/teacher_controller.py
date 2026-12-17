"""Teacher pages. The dashboard's exam list is browser-only for now; it is saved to MySQL from US-02."""
from app.controllers.base_controller import BaseController


class TeacherController(BaseController):
    def dashboard(self):
        return self.render("teacher/dashboard.html")

    def practice_bank(self):
        """Teacher authoring for exam-less practice questions (US-30)."""
        return self.render("teacher/practice.html")

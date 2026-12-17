"""Home page: the public landing page for visitors, or the right dashboard for a logged-in user."""
from app.controllers.base_controller import BaseController

# Which page each role lands on after login. Students start at their dashboard and reach
# the exam workspace through My exams.
DASHBOARDS = {
    "teacher": "teacher.dashboard",
    "student": "student.dashboard",
    "admin": "admin.users",          # the admin's first job is adding teachers and students
}


class MainController(BaseController):
    def home(self):
        if self.current_user is None:
            return self.render("landing.html")

        endpoint = DASHBOARDS.get(self.current_user.role)
        if endpoint:
            return self.redirect_to(endpoint)
        return self.render("home.html")

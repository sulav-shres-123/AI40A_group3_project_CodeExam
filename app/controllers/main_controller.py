"""Home page: the public landing page for visitors, or the right dashboard for a logged-in user."""
from flask import g, redirect, url_for

from app.controllers.base_controller import BaseController

# Which page each role lands on after login. Admin keeps the placeholder until US-29.
DASHBOARDS = {
    "teacher": "teacher.dashboard",
    "student": "student.dashboard",
}


class MainController(BaseController):
    def home(self):
        if g.user is None:
            return self.render("landing.html")

        endpoint = DASHBOARDS.get(g.user.role)
        if endpoint:
            return redirect(url_for(endpoint))
        return self.render("home.html")

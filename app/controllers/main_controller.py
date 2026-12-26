"""Home page: the public landing page for visitors, or the right dashboard for a logged-in user."""
import os
from xml.sax.saxutils import escape

from flask import Response, abort, current_app, send_from_directory

from app.controllers.base_controller import BaseController
from app.models.user import User

# The generated avatar: initials in the accent ink on the soft accent tint (app.css .avatar).
AVATAR_BACKGROUND = "#e3f0ff"
AVATAR_INK = "#0040bb"


def _initials(name):
    parts = [part for part in (name or "").split() if part]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()

# Which page each role lands on after login. Students start at their dashboard and reach
# the exam workspace through My exams.
DASHBOARDS = {
    "teacher": "teacher.dashboard",
    "student": "student.dashboard",
    "admin": "admin.dashboard",
}


class MainController(BaseController):
    def home(self):
        if self.current_user is None:
            return self.render("landing.html")

        endpoint = DASHBOARDS.get(self.current_user.role)
        if endpoint:
            return self.redirect_to(endpoint)
        return self.render("home.html")

    def privacy(self):
        """Public privacy notice: what personal data CodeExam collects, why, how long
        it is kept, and how a user can ask for a copy or deletion."""
        return self.render("privacy.html")

    def accessibility(self):
        """Public accessibility statement and WCAG 2.2 AA target."""
        return self.render("accessibility.html")

    def avatar(self, user_id):
        """The user's uploaded photo, or a generated initials avatar when none is uploaded."""
        user = User.find_by_id(user_id)
        if user is None:
            abort(404)

        upload_dir = current_app.config["AVATAR_UPLOAD_DIR"]
        if user.profile_photo:
            filename = os.path.basename(user.profile_photo)
            if os.path.isfile(os.path.join(upload_dir, filename)):
                response = send_from_directory(upload_dir, filename, max_age=0)
                response.headers["Cache-Control"] = "no-cache"
                response.headers["X-Content-Type-Options"] = "nosniff"
                return response

        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" role="img">'
            f'<rect width="64" height="64" rx="32" fill="{AVATAR_BACKGROUND}"/>'
            '<text x="32" y="41" text-anchor="middle" '
            'font-family="Segoe UI, Arial, sans-serif" font-size="24" font-weight="600" '
            f'fill="{AVATAR_INK}">{escape(_initials(user.name))}</text></svg>'
        )
        response = Response(svg, mimetype="image/svg+xml")
        response.headers["Cache-Control"] = "no-cache"
        return response

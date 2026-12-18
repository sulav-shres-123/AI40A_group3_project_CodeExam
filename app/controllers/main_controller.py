"""Home page: the public landing page for visitors, or the right dashboard for a logged-in user."""
import os
import zlib
from xml.sax.saxutils import escape

from flask import Response, abort, current_app, send_from_directory

from app.controllers.base_controller import BaseController
from app.models.user import User

AVATAR_COLORS = (
    "#1e40af", "#0f766e", "#7c3aed", "#b45309",
    "#be123c", "#0369a1", "#15803d", "#4338ca",
)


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

        color = AVATAR_COLORS[zlib.crc32((user.name or str(user.id)).encode("utf-8"))
                              % len(AVATAR_COLORS)]
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" role="img">'
            f'<rect width="64" height="64" rx="32" fill="{color}"/>'
            '<text x="32" y="41" text-anchor="middle" '
            'font-family="Segoe UI, Arial, sans-serif" font-size="26" font-weight="700" '
            f'fill="#ffffff">{escape(_initials(user.name))}</text></svg>'
        )
        response = Response(svg, mimetype="image/svg+xml")
        response.headers["Cache-Control"] = "no-cache"
        return response

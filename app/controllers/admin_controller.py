"""Admin pages (US-29): users, classes and the roster upload."""
from app.controllers.base_controller import BaseController
from app.models.school_class import SchoolClass
from app.models.user import User


class AdminController(BaseController):
    def users(self):
        """Add teachers and students, reset passwords. The list is drawn here first, then
        admin_users.js keeps it up to date from the JSON API."""
        return self.render("admin/users.html", users=User.list_all())

    def classes(self):
        return self.render("admin/classes.html", classes=SchoolClass.list_all())

    def roster(self):
        """US-07: the admin's roster upload page (data loads from the JSON API)."""
        return self.render("admin/roster.html")

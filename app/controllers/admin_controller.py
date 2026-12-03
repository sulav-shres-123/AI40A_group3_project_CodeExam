"""Admin pages (US-29): bare tables of users and classes. The frontend styles them later."""
from app.controllers.base_controller import BaseController
from app.models.school_class import SchoolClass
from app.models.user import User


class AdminController(BaseController):
    def users(self):
        return self.render("admin/users.html", users=User.list_all())

    def classes(self):
        return self.render("admin/classes.html", classes=SchoolClass.list_all())

    def roster(self):
        """US-07: the admin's roster upload page (data loads from the JSON API)."""
        return self.render("admin/roster.html")

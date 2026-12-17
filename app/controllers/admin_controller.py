"""Admin pages (US-29): overview dashboard, users, classes and the roster upload."""
from app.controllers.base_controller import BaseController
from app.models.audit_log import AuditLog
from app.models.school_class import SchoolClass
from app.models.user import User


class AdminController(BaseController):
    def _page(self, template, active_page, **context):
        """Render an admin page inside the shared dashboard shell (sidebar + counts)."""
        context.setdefault("users", User.list_all())
        context.setdefault("classes", SchoolClass.list_all())
        nav = {"users": len(context["users"]), "classes": len(context["classes"])}
        return self.render(template, active_page=active_page, nav=nav, **context)

    def dashboard(self):
        users = User.list_all()
        classes = SchoolClass.list_all()
        names = {user.id: user.name for user in users}
        stats = {
            "users": len(users),
            "teachers": sum(1 for user in users if user.role == "teacher"),
            "students": sum(1 for user in users if user.role == "student"),
            "admins": sum(1 for user in users if user.role == "admin"),
            "inactive": sum(1 for user in users if not user.active),
            "classes": len(classes),
        }
        recent_audit = [
            {
                "action": row.action,
                "actor": names.get(row.actor_id, f"#{row.actor_id}"),
                "target": f"{row.target_type} #{row.target_id}" if row.target_type else "—",
                "when": (row.created_at.strftime("%Y-%m-%d %H:%M")
                         if hasattr(row.created_at, "strftime") else str(row.created_at or "")),
            }
            for row in AuditLog.list_recent(10)
        ]
        return self._page("admin/dashboard.html", "dashboard", users=users, classes=classes,
                          stats=stats, recent_audit=recent_audit)

    def users(self):
        """Add teachers and students, edit them, reset passwords. The list is drawn here
        first; admin_users.js keeps it up to date from the JSON API."""
        return self._page("admin/users.html", "users", users=User.list_all())

    def classes(self):
        return self._page("admin/classes.html", "classes", classes=SchoolClass.list_all())

    def roster(self):
        """US-07: the admin's roster upload page (data loads from the JSON API)."""
        return self._page("admin/roster.html", "roster")

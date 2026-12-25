"""Admin pages (US-29): overview dashboard, users, classes and the roster upload."""
from app.controllers.base_controller import BaseController
from app.models.audit_log import AuditLog
from app.models.school_class import SchoolClass
from app.models.user import User


AUDIT_PAGE_LIMIT = 200          # the Audit log page shows this many of the latest changes


class AdminController(BaseController):
    @staticmethod
    def _audit_rows(names, limit):
        """The latest audit entries, newest first, with names in place of ids."""
        from app.services.audit_targets import target_labels

        entries = AuditLog.list_recent(limit)
        labels = target_labels(entries)
        return [
            {
                "action": row.action,
                "actor": names.get(row.actor_id, "A deleted user" if row.actor_id else "System"),
                "target": labels.get((row.target_type, row.target_id), "—"),
                "when": row.created_at,                    # shown with |local_time
            }
            for row in entries
        ]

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
        recent_audit = self._audit_rows(names, 8)
        return self._page("admin/dashboard.html", "dashboard", users=users, classes=classes,
                          stats=stats, recent_audit=recent_audit)

    def audit_log_page(self):
        """The audit log, read only (append-only from the UI; admins only)."""
        users = User.list_all()
        names = {user.id: user.name for user in users}
        return self._page("admin/audit.html", "audit", users=users,
                          rows=self._audit_rows(names, AUDIT_PAGE_LIMIT), limit=AUDIT_PAGE_LIMIT)

    def users(self):
        """Add teachers and students, edit them, reset passwords. The list is drawn here
        first; admin_users.js keeps it up to date from the JSON API."""
        return self._page("admin/users.html", "users", users=User.list_all())

    def classes(self):
        return self._page("admin/classes.html", "classes", classes=SchoolClass.list_all())

    def roster(self):
        """US-07: the admin's roster upload page (data loads from the JSON API)."""
        return self._page("admin/roster.html", "roster")

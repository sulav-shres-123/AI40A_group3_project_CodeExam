"""JSON endpoints for admins: users, roles and the audit log (US-29).

Only admins create accounts (no public sign-up, changed 1 Dec). A new or reset account gets a
temporary password: it is returned ONCE, to the admin, in the response that created it, and is
never stored in plain text or written to the audit log.

Since 17 Dec the new user is also emailed their sign-in details (app/services/mailer.py), after
the account is saved. email_sent in the reply says whether that worked; if not, the admin
passes the temporary password on themselves.

Every change to a user writes an audit_log row in the same transaction.
Replies, lookups, transactions and the audit row come from BaseController.
"""
import re

import pymysql
from flask import request

from app.controllers.api.helpers import parse_number
from app.controllers.base_controller import BaseController
from app.models.audit_log import AuditLog
from app.models.user import User
from app.services import mailer

DEFAULT_AUDIT_LIMIT = 50
MAX_AUDIT_LIMIT = 500
MAX_NAME = 120
MAX_EMAIL = 255
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
EMAIL_TAKEN = "An account with this email already exists."


def _read_name(data, errors):
    value = data.get("name")
    if not isinstance(value, str) or not value.strip():
        errors["name"] = "A name is required."
        return None
    if len(value.strip()) > MAX_NAME:
        errors["name"] = f"Must be {MAX_NAME} characters or fewer."
        return None
    return value.strip()


def _read_email(data, errors, *, current_user_id=None):
    """Valid and not used by any other account (emails are compared lower-case)."""
    value = data.get("email")
    if not isinstance(value, str) or not value.strip():
        errors["email"] = "An email is required."
        return None
    email = value.strip().lower()
    if len(email) > MAX_EMAIL or not EMAIL_PATTERN.match(email):
        errors["email"] = "Enter a valid email address."
        return None
    owner = User.find_by_email(email)
    if owner is not None and owner.id != current_user_id:
        errors["email"] = EMAIL_TAKEN
        return None
    return email


class AdminApiController(BaseController):
    def list_users(self):
        """Everyone, with their classes (taught or enrolled in) and whether they still have
        to replace a temporary password. Three queries in total, never one per user."""
        db = User.db()
        classes = {}
        for row in db.fetch_all(
                """SELECT cs.student_id AS user_id, c.name, c.section
                   FROM class_students cs JOIN classes c ON c.id = cs.class_id
                   UNION ALL
                   SELECT c.teacher_id, c.name, c.section FROM classes c
                   ORDER BY name, section"""):
            classes.setdefault(row["user_id"], []).append(f"{row['name']} – {row['section']}")
        items = []
        for user in User.list_all():
            item = user.to_dict()
            item["classes"] = classes.get(user.id, [])
            # True until the user signs in and replaces the temporary one (US-11).
            item["first_login_pending"] = user.must_change_password
            items.append(item)
        return self.ok(items)

    def create_user(self):
        data, failure = self.json_body()
        if failure:
            return failure

        errors = {}
        name = _read_name(data, errors)
        email = _read_email(data, errors)
        role = data.get("role")
        if role not in User.ROLES:
            errors["role"] = "Must be student, teacher or admin."
        if errors:
            return self.invalid(errors)

        try:
            with self.transaction():
                user, temporary_password = User.create_with_temporary_password(name, email, role)
                self.audit("user.created", "user", user.id, {"role": role})
        except pymysql.err.IntegrityError:
            # Someone created the same email a moment ago.
            return self.error(EMAIL_TAKEN, fields={"email": EMAIL_TAKEN})

        email_sent = mailer.send(mailer.account_message(user, temporary_password))
        return self.created({"user": user.to_dict(), "temporary_password": temporary_password,
                             "email_sent": email_sent})

    def update_user(self, user_id):
        user, failure = self.find_or_404(User, user_id, "User not found.")
        if failure:
            return failure

        data, failure = self.json_body()
        if failure:
            return failure
        if not any(key in data for key in ("role", "active", "name", "email")):
            message = "Send role, active, name and/or email."
            return self.error(message, fields={key: message for key in ("role", "active")})

        fields = {}
        role = data.get("role", user.role)
        if role not in User.ROLES:
            fields["role"] = "Must be student, teacher or admin."
        active = data.get("active", user.active)
        if not isinstance(active, bool):
            fields["active"] = "Must be true or false."
        name = _read_name(data, fields) if "name" in data else user.name
        email = (_read_email(data, fields, current_user_id=user.id) if "email" in data
                 else user.email)
        if fields:
            return self.invalid(fields)

        if user.id == self.current_user.id:
            # An admin can't lock themselves out of the admin pages.
            if not active:
                return self.error("You can't deactivate your own account.", status=409)
            if role != "admin":
                return self.error("You can't remove your own admin role.", status=409)

        old_details = {"name": user.name, "email": user.email}
        new_details = {"name": name, "email": email}
        changed = [key for key in ("name", "email") if old_details[key] != new_details[key]]

        try:
            with self.transaction():
                if changed:
                    user.update_details(name=name, email=email)
                    self.audit("user.updated", "user", user.id,
                               {"from": {key: old_details[key] for key in changed},
                                "to": {key: new_details[key] for key in changed}})
                if role != user.role:
                    old_role = user.role
                    user.set_role(role)
                    self.audit("user.role_changed", "user", user.id,
                               {"from": old_role, "to": role})
                if active != user.active:
                    user.set_active(active)
                    self.audit("user.activated" if active else "user.deactivated",
                               "user", user.id)
        except pymysql.err.IntegrityError:
            return self.error(EMAIL_TAKEN, fields={"email": EMAIL_TAKEN})

        return self.ok(User.find_by_id(user.id).to_dict())

    def reset_password(self, user_id):
        user, failure = self.find_or_404(User, user_id, "User not found.")
        if failure:
            return failure
        if user.id == self.current_user.id:
            return self.error("Change your own password from your account page instead.",
                              status=409)
        with self.transaction():
            temporary_password = user.reset_temporary_password()
            self.audit("user.password_reset", "user", user.id)
        email_sent = mailer.send(mailer.account_message(user, temporary_password, reset=True))
        return self.ok({"temporary_password": temporary_password, "email_sent": email_sent})

    def audit_log(self):
        limit = DEFAULT_AUDIT_LIMIT
        if "limit" in request.args:
            limit, message = parse_number(request.args.get("limit"), "limit", integer=True,
                                          minimum=1, maximum=MAX_AUDIT_LIMIT)
            if message:
                return self.error(message, fields={"limit": message})
        return self.ok([row.to_dict() for row in AuditLog.list_recent(limit)])

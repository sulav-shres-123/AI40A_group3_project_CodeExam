"""JSON endpoints for admins: users, roles and the audit log (US-29).

Only admins create accounts (no public sign-up, changed 1 Dec). A new or reset account gets a
temporary password: it is returned ONCE, to the admin, in the response that created it, and is
never stored in plain text or written to the audit log.

Every change to a user writes an audit_log row in the same transaction.
"""
import re

import pymysql
from flask import g, jsonify, request

from app.controllers.api.helpers import error, parse_number
from app.database import get_db
from app.models.audit_log import AuditLog
from app.models.user import User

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


class AdminApiController:
    def list_users(self):
        return jsonify([user.to_dict() for user in User.list_all()])

    def create_user(self):
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return error("Send a JSON object.")

        errors = {}
        name = _read_name(data, errors)
        email = _read_email(data, errors)
        role = data.get("role")
        if role not in User.ROLES:
            errors["role"] = "Must be student, teacher or admin."
        if errors:
            return error("Please fix the highlighted fields.", fields=errors)

        try:
            with get_db().transaction():
                user, temporary_password = User.create_with_temporary_password(name, email, role)
                AuditLog.write(g.user.id, "user.created", "user", user.id, {"role": role})
        except pymysql.err.IntegrityError:
            # Someone created the same email a moment ago.
            return error(EMAIL_TAKEN, fields={"email": EMAIL_TAKEN})

        response = jsonify({"user": user.to_dict(), "temporary_password": temporary_password})
        response.status_code = 201
        return response

    def update_user(self, user_id):
        user = User.find_by_id(user_id)
        if user is None:
            return error("User not found.", status=404)

        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return error("Send a JSON object.")
        if not any(key in data for key in ("role", "active", "name", "email")):
            message = "Send role, active, name and/or email."
            return error(message, fields={key: message for key in ("role", "active")})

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
            return error("Please fix the highlighted fields.", fields=fields)

        if user.id == g.user.id:
            # An admin can't lock themselves out of the admin pages.
            if not active:
                return error("You can't deactivate your own account.", status=409)
            if role != "admin":
                return error("You can't remove your own admin role.", status=409)

        old_details = {"name": user.name, "email": user.email}
        new_details = {"name": name, "email": email}
        changed = [key for key in ("name", "email") if old_details[key] != new_details[key]]

        try:
            with get_db().transaction():
                if changed:
                    user.update_details(name=name, email=email)
                    AuditLog.write(g.user.id, "user.updated", "user", user.id,
                                   {"from": {key: old_details[key] for key in changed},
                                    "to": {key: new_details[key] for key in changed}})
                if role != user.role:
                    old_role = user.role
                    user.set_role(role)
                    AuditLog.write(g.user.id, "user.role_changed", "user", user.id,
                                   {"from": old_role, "to": role})
                if active != user.active:
                    user.set_active(active)
                    AuditLog.write(g.user.id, "user.activated" if active else "user.deactivated",
                                   "user", user.id)
        except pymysql.err.IntegrityError:
            return error(EMAIL_TAKEN, fields={"email": EMAIL_TAKEN})

        return jsonify(User.find_by_id(user.id).to_dict())

    def reset_password(self, user_id):
        user = User.find_by_id(user_id)
        if user is None:
            return error("User not found.", status=404)
        if user.id == g.user.id:
            return error("Change your own password from your account page instead.", status=409)
        with get_db().transaction():
            temporary_password = user.reset_temporary_password()
            AuditLog.write(g.user.id, "user.password_reset", "user", user.id)
        return jsonify({"temporary_password": temporary_password})

    def audit_log(self):
        limit = DEFAULT_AUDIT_LIMIT
        if "limit" in request.args:
            limit, message = parse_number(request.args.get("limit"), "limit", integer=True,
                                          minimum=1, maximum=MAX_AUDIT_LIMIT)
            if message:
                return error(message, fields={"limit": message})
        return jsonify([row.to_dict() for row in AuditLog.list_recent(limit)])

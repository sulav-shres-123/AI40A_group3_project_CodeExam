"""JSON endpoints for admins: users, roles and the audit log (US-29).

Every change to a user writes an audit_log row in the same transaction.
"""
from flask import g, jsonify, request

from app.controllers.api.helpers import error, parse_number
from app.database import get_db
from app.models.audit_log import AuditLog
from app.models.user import User

DEFAULT_AUDIT_LIMIT = 50
MAX_AUDIT_LIMIT = 500


class AdminApiController:
    def list_users(self):
        return jsonify([user.to_dict() for user in User.list_all()])

    def update_user(self, user_id):
        user = User.find_by_id(user_id)
        if user is None:
            return error("User not found.", status=404)

        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return error("Send a JSON object.")
        if "role" not in data and "active" not in data:
            return error("Send role and/or active.",
                         fields={"role": "Send role or active.", "active": "Send role or active."})

        fields = {}
        role = data.get("role", user.role)
        if role not in User.ROLES:
            fields["role"] = "Must be student, teacher or admin."
        active = data.get("active", user.active)
        if not isinstance(active, bool):
            fields["active"] = "Must be true or false."
        if fields:
            return error("Please fix the highlighted fields.", fields=fields)

        if user.id == g.user.id:
            # An admin can't lock themselves out of the admin pages.
            if not active:
                return error("You can't deactivate your own account.", status=409)
            if role != "admin":
                return error("You can't remove your own admin role.", status=409)

        with get_db().transaction():
            if role != user.role:
                old_role = user.role
                user.set_role(role)
                AuditLog.write(g.user.id, "user.role_changed", "user", user.id,
                               {"from": old_role, "to": role})
            if active != user.active:
                user.set_active(active)
                AuditLog.write(g.user.id, "user.activated" if active else "user.deactivated",
                               "user", user.id)

        return jsonify(user.to_dict())

    def audit_log(self):
        limit = DEFAULT_AUDIT_LIMIT
        if "limit" in request.args:
            limit, message = parse_number(request.args.get("limit"), "limit", integer=True,
                                          minimum=1, maximum=MAX_AUDIT_LIMIT)
            if message:
                return error(message, fields={"limit": message})
        return jsonify([row.to_dict() for row in AuditLog.list_recent(limit)])

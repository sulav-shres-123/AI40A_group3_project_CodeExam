"""Parent of every controller, page or JSON (/api).

Everything a controller does more than once lives here: who is logged in, rendering and
redirecting, JSON replies, reading the JSON body, finding a record or answering 404,
checking ownership (403), the student's exam session, transactions and the audit log.
"""
from flask import flash, g, jsonify, redirect, render_template, request, url_for

from app.controllers.api.helpers import error as json_error
from app.database import get_db
from app.models.audit_log import AuditLog
from app.services.sessions import SessionRefused, require_active_session

INVALID = "Please fix the highlighted fields."


class BaseController:
    # ------------------------------------------------------------------ who is asking
    @property
    def current_user(self):
        """The logged-in user (set by app.auth before each request), or None."""
        return getattr(g, "user", None)

    @property
    def is_admin(self):
        user = self.current_user
        return user is not None and user.role == "admin"

    # ------------------------------------------------------------------ pages
    def render(self, template, **context):
        return render_template(template, **context)

    def redirect_to(self, endpoint, **values):
        return redirect(url_for(endpoint, **values))

    def flash_message(self, text, category="success"):
        flash(text, category)

    def form_value(self, name, default=""):
        return request.form.get(name, default)

    # ------------------------------------------------------------------ JSON replies
    def ok(self, body, status=200):
        response = jsonify(body)
        response.status_code = status
        return response

    def created(self, body):
        return self.ok(body, status=201)

    def no_content(self):
        return "", 204

    def error(self, message, status=400, fields=None):
        """{"error": <kind>, "message": ..., "fields": ...} with the status: "validation"
        for bad input, "forbidden" for 403, "conflict" for 409 (see helpers.ERROR_KINDS)."""
        return json_error(message, status=status, fields=fields)

    def invalid(self, fields, message=INVALID):
        """400 with the per-field messages a form highlights."""
        return self.error(message, fields=fields)

    # ------------------------------------------------------------------ reading the request
    def json_body(self, allow_empty=False):
        """The request's JSON object: (data, None), or (None, error_response).
        allow_empty=True treats a missing or empty body as {}."""
        data = request.get_json(silent=True)
        if allow_empty and not data:
            data = {}
        if not isinstance(data, dict):
            return None, self.error("Send a JSON object.")
        return data, None

    # ------------------------------------------------------------------ finding records
    def find_or_404(self, model, record_id, message):
        """Works with any model (polymorphism): (record, None) or (None, 404 response)."""
        record = model.find_by_id(record_id)
        if record is None:
            return None, self.error(message, status=404)
        return record, None

    def find_owned(self, model, record_id, not_found, forbidden):
        """Like find_or_404, plus 403 unless record.is_owned_by(current_user)."""
        record, failure = self.find_or_404(model, record_id, not_found)
        if failure:
            return None, failure
        if not record.is_owned_by(self.current_user):
            return None, self.error(forbidden, status=403)
        return record, None

    def active_session(self, session_id):
        """The current student's own active session, before its deadline:
        (session, None), or (None, 403/404/409 response)."""
        try:
            return require_active_session(session_id, self.current_user.id), None
        except SessionRefused as refused:
            return None, self.error(refused.message, status=refused.status)

    # ------------------------------------------------------------------ writing
    def transaction(self):
        """with self.transaction(): ...  (all or nothing)."""
        return get_db().transaction()

    def audit(self, action, target_type, target_id, details=None):
        """One audit_log row by the current user. Call it inside self.transaction()."""
        return AuditLog.write(self.current_user.id, action, target_type, target_id, details)

"""Who is logged in, and decorators that protect pages: login_required, role_required, admin_required."""
from functools import wraps

from flask import abort, current_app, g, jsonify, redirect, request, session, url_for

from app.models.user import User


def load_current_user():
    """Runs before every request (registered in create_app)."""
    user_id = session.get("user_id")
    g.user = User.find_by_id(user_id) if user_id else None
    if g.user is not None and not g.user.active:   # deactivated users are logged out at once
        session.clear()
        g.user = None


def _wants_json():
    return request.path.startswith("/api/")


# What a user with a temporary password may still open (US-11): the page to set their own
# password, logout, login (so someone else can sign in on this browser) and static files.
PASSWORD_CHANGE_ALLOWED = {"auth.change_password", "auth.logout", "auth.login", "main.avatar",
                           "main.privacy", "main.accessibility", "auth.privacy_acknowledgement",
                           "static"}

PRIVACY_NOTICE_VERSION = "2026-12-26"


def require_password_change():
    """Runs before every request, after load_current_user (registered in create_app).

    A user signed in with a temporary password can't use the app until they set their own:
    pages redirect to /account/password, and /api/ routes answer 403.
    """
    user = g.get("user")
    if user is None or not user.must_change_password:
        return None
    if request.endpoint in PASSWORD_CHANGE_ALLOWED:
        return None
    if _wants_json():
        return jsonify(error="password_change_required",
                       message="Set your own password before continuing."), 403
    return redirect(url_for("auth.change_password"))


def require_privacy_acknowledgement():
    """Require signed-in users to acknowledge the current privacy notice once per version."""
    if not current_app.config.get("PRIVACY_ACKNOWLEDGEMENT_REQUIRED", True):
        return None
    user = g.get("user")
    if user is None:
        return None
    if request.endpoint in {"auth.privacy_acknowledgement", "auth.logout", "auth.login",
                            "main.privacy", "main.accessibility", "static"}:
        return None
    if user.privacy_notice_version == PRIVACY_NOTICE_VERSION:
        return None
    if _wants_json():
        return jsonify(error="privacy_acknowledgement_required",
                       message="Acknowledge the privacy notice before continuing."), 403
    return redirect(url_for("auth.privacy_acknowledgement"))


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            if _wants_json():
                return jsonify(error="login_required", message="Please log in."), 401
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def role_required(*roles):
    """Use like:  @role_required("teacher", "admin")"""
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if g.user.role not in roles:
                if _wants_json():
                    return jsonify(error="forbidden", message="You don't have access to this."), 403
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


def admin_required(view):
    """Kept so the lesson's name still works."""
    return role_required("admin")(view)

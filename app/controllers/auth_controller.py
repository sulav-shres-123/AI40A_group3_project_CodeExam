"""Login, logout and setting your own password.

There is no public sign-up: only admins create accounts (changed 1 Dec). An account made by an
admin starts with a temporary password that the user must replace at first login (US-11).
"""
from flask import flash, g, redirect, request, session, url_for

from app.controllers.base_controller import BaseController
from app.database import get_db
from app.models.audit_log import AuditLog
from app.models.user import User

GENERIC_LOGIN_ERROR = "Wrong email or password."
MIN_PASSWORD_LENGTH = 8


class AuthController(BaseController):
    def login(self):
        if request.method == "GET":
            return self.render("auth/login.html")

        email = request.form.get("email", "")
        password = request.form.get("password", "")
        user = User.find_by_email(email) if email else None
        if user is None or not user.active or not user.check_password(password):
            # Same message for every failure, so nobody can tell which emails exist (US-01)
            return self.render("auth/login.html", error=GENERIC_LOGIN_ERROR, email=email), 401

        session.clear()                       # fresh session on login
        session["user_id"] = user.id

        next_url = request.args.get("next", "")
        if not next_url.startswith("/") or next_url.startswith("//"):   # only our own pages
            next_url = url_for("main.home")
        return redirect(next_url)

    def logout(self):                         # POST only, so another site can't log people out
        session.clear()
        return redirect(url_for("auth.login"))

    def change_password(self):
        """Set your own password. Required after signing in with a temporary one (US-11)."""
        user = g.user
        if request.method == "GET":
            return self.render("auth/change_password.html", errors={},
                               forced=user.must_change_password)

        current = request.form.get("current_password", "")
        new = request.form.get("new_password", "")
        confirm = request.form.get("confirm_password", "")

        errors = {}
        if not user.check_password(current):
            errors["current_password"] = "That isn't your current password."
        if len(new) < MIN_PASSWORD_LENGTH:
            errors["new_password"] = f"Use at least {MIN_PASSWORD_LENGTH} characters."
        elif new == current:
            errors["new_password"] = "Choose a password different from your current one."
        if confirm != new:
            errors["confirm_password"] = "The two new passwords don't match."
        if errors:
            # Never send any password back to the browser.
            return self.render("auth/change_password.html", errors=errors,
                               forced=user.must_change_password), 400

        with get_db().transaction():
            user.set_password(new)
            AuditLog.write(user.id, "user.password_changed", "user", user.id)
        flash("Your new password is saved.", "success")
        return redirect(url_for("main.home"))

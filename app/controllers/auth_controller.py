"""Login, logout and setting your own password.

There is no public sign-up: only admins create accounts (changed 1 Dec). An account made by an
admin starts with a temporary password that the user must replace at first login (US-11).
"""
from flask import redirect, request, session

from app.controllers.base_controller import BaseController
from app.models.user import User

GENERIC_LOGIN_ERROR = "Wrong email or password."
MIN_PASSWORD_LENGTH = 8


class AuthController(BaseController):
    def login(self):
        if request.method == "GET":
            return self.render("auth/login.html")

        email = self.form_value("email")
        password = self.form_value("password")
        user = User.find_by_email(email) if email else None
        if user is None or not user.active or not user.check_password(password):
            # Same message for every failure, so nobody can tell which emails exist (US-01)
            return self.render("auth/login.html", error=GENERIC_LOGIN_ERROR, email=email), 401

        session.clear()                       # fresh session on login
        session["user_id"] = user.id

        next_url = request.args.get("next", "")
        if not next_url.startswith("/") or next_url.startswith("//"):   # only our own pages
            return self.redirect_to("main.home")
        return redirect(next_url)

    def logout(self):                         # POST only, so another site can't log people out
        session.clear()
        return self.redirect_to("auth.login")

    def change_password(self):
        """Set your own password. Required after signing in with a temporary one (US-11)."""
        user = self.current_user
        if request.method == "GET":
            return self.render("auth/change_password.html", errors={},
                               forced=user.must_change_password)

        current = self.form_value("current_password")
        new = self.form_value("new_password")
        confirm = self.form_value("confirm_password")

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

        with self.transaction():
            user.set_password(new)
            self.audit("user.password_changed", "user", user.id)
        self.flash_message("Your new password is saved.")
        return self.redirect_to("main.home")


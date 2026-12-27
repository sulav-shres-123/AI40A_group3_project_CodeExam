"""Login, logout, setting your own password and changing your profile photo.

There is no public sign-up: only admins create accounts (changed 1 Dec). An account made by an
admin starts with a temporary password that the user must replace at first login (US-11).
"""
import os
import secrets

from flask import current_app, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from app.controllers.base_controller import BaseController
from app.models.school_class import SchoolClass
from app.models.user import User
from app.services.profile_photo import PhotoError, prepare_profile_photo
from app.services.rate_limit import limiter_for
from app.services.personal_data import personal_data_json_response
from app.auth import PRIVACY_NOTICE_VERSION

GENERIC_LOGIN_ERROR = "Wrong email or password."
DEACTIVATED_ERROR = ("This account has been deactivated. Ask your administrator if you"
                     " need it back.")
MIN_PASSWORD_LENGTH = 8
# Checked when the email is unknown, so that answer takes as long as a wrong password does.
NOBODYS_HASH = generate_password_hash(secrets.token_urlsafe(16))


def _photo_path(filename):
    return os.path.join(current_app.config["AVATAR_UPLOAD_DIR"], os.path.basename(filename))


def _remove_photo_file(filename):
    if not filename:
        return
    try:
        os.remove(_photo_path(filename))
    except FileNotFoundError:
        pass


def render_profile_photo_page(user, error=None):
    """Render the photo page inside the user's dashboard shell so the sidebar stays visible."""
    role = user.role
    template = (f"auth/profile_photo_{role}.html"
                if role in ("student", "teacher", "admin") else "auth/profile_photo.html")
    dashboards = {
        "student": "student.dashboard",
        "teacher": "teacher.dashboard",
        "admin": "admin.dashboard",
    }
    context = {
        "error": error,
        "active_page": "profile",
        "dashboard_url": url_for(dashboards.get(role, "main.home")),
    }
    if role == "admin":
        context["nav"] = {"users": len(User.list_all()),
                          "classes": len(SchoolClass.list_all())}
    return render_template(template, **context)


class AuthController(BaseController):
    def login(self):
        if request.method == "GET":
            return self.render("auth/login.html")

        email = self.form_value("email")
        password = self.form_value("password")
        limits = self._login_limits(email)
        wait = max(limiter.wait(key) for limiter, key in limits)
        if wait:
            return self._too_many_logins(email, wait)

        user = User.find_by_email(email) if email else None
        if user is None:
            check_password_hash(NOBODYS_HASH, password)
        if user is None or not user.check_password(password):
            for limiter, key in limits:
                limiter.hit(key)
            # Same message for every failure, so nobody can tell which emails exist (US-01)
            return self.render("auth/login.html", error=GENERIC_LOGIN_ERROR, email=email), 401
        limiter, key = limits[0]
        limiter.forget(key)
        if not user.active:
            # Only someone who knows the password learns the account is switched off.
            return self.render("auth/login.html", error=DEACTIVATED_ERROR, email=email), 403

        session.clear()                       # fresh session on login
        session["user_id"] = user.id

        next_url = request.args.get("next", "")
        if not next_url.startswith("/") or next_url.startswith("//"):   # only our own pages
            return self.redirect_to("main.home")
        return redirect(next_url)

    @staticmethod
    def _login_limits(email):
        """(limiter, key) pairs that count this visitor's failed logins."""
        config = current_app.config
        window = config["LOGIN_FAIL_WINDOW_SECONDS"]
        address = request.remote_addr or ""
        return [
            (limiter_for(current_app, "login", config["LOGIN_FAIL_LIMIT"], window),
             (address, email.strip().lower())),
            (limiter_for(current_app, "login_address",
                         config["LOGIN_FAIL_LIMIT_PER_ADDRESS"], window), address),
        ]

    def _too_many_logins(self, email, wait):
        """429. It counts the typed email whether or not it exists, so it reveals nothing."""
        minutes = max(1, -(-wait // 60))
        message = (f"Too many failed attempts. Wait {minutes} "
                   f"minute{'' if minutes == 1 else 's'} and try again.")
        return self.render("auth/login.html", error=message, email=email), 429, {
            "Retry-After": str(wait)}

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

    def privacy_acknowledgement(self):
        """Require explicit acknowledgement of the current public privacy notice."""
        user = self.current_user
        if request.method == "GET":
            return self.render("auth/privacy_acknowledgement.html",
                               privacy_notice_version=PRIVACY_NOTICE_VERSION)

        if self.form_value("acknowledge_privacy") != "yes":
            return self.render("auth/privacy_acknowledgement.html",
                               privacy_notice_version=PRIVACY_NOTICE_VERSION,
                               error="Tick the acknowledgement to continue."), 400

        with self.transaction():
            user.acknowledge_privacy(PRIVACY_NOTICE_VERSION)
            self.audit("user.privacy_acknowledged", "user", user.id,
                       details={"privacy_notice_version": PRIVACY_NOTICE_VERSION})
        self.flash_message("Privacy notice acknowledged.")
        return self.redirect_to("main.home")

    def personal_data_export(self):
        """Download the logged-in user's own personal-data export as JSON."""
        user = self.current_user
        with self.transaction():
            self.audit("user.data_exported", "user", user.id,
                       details={"format": "application/json"})
        return personal_data_json_response(user)

    def personal_data(self):
        """Self-service export and a clearly explained erasure/deactivation request."""
        user = self.current_user
        if request.method == "GET":
            return self.render("auth/personal_data.html")

        if self.form_value("action") == "request_deletion":
            confirm = self.form_value("confirm_deletion")
            if confirm != "DELETE MY ACCOUNT":
                return self.render("auth/personal_data.html",
                                   error="Type DELETE MY ACCOUNT to confirm."), 400
            with self.transaction():
                user.set_active(False)
                self.audit("user.deletion_requested", "user", user.id,
                           details={"effect": "account_deactivated_pending_review",
                                    "preserved_for": "academic_records_and_legal_review"})
            session.clear()
            self.flash_message("Deletion requested. The account is deactivated and sent for review.")
            return self.redirect_to("auth.login")

        return self.render("auth/personal_data.html", error="Unknown data action."), 400

    def profile_photo(self):
        """Upload or remove the logged-in user's own profile photo."""
        user = self.current_user
        if request.method == "GET":
            return render_profile_photo_page(user)

        if self.form_value("action") == "remove":
            old_photo = user.profile_photo
            with self.transaction():
                user.save(profile_photo=None)
                self.audit("user.profile_photo_removed", "user", user.id)
            _remove_photo_file(old_photo)
            self.flash_message("Your profile photo was removed.")
            return self.redirect_to("auth.profile_photo")

        upload = request.files.get("photo")
        if upload is None or not upload.filename:
            return render_profile_photo_page(
                user, "Choose a photo to upload first."), 400

        data = upload.read()
        try:
            data = prepare_profile_photo(
                data, max_bytes=current_app.config["MAX_PROFILE_PHOTO_BYTES"])
        except PhotoError as problem:
            return render_profile_photo_page(user, str(problem)), 400

        upload_dir = current_app.config["AVATAR_UPLOAD_DIR"]
        os.makedirs(upload_dir, exist_ok=True)
        filename = f"user-{user.id}-{secrets.token_hex(8)}.jpg"
        path = os.path.join(upload_dir, filename)
        with open(path, "wb") as photo_file:
            photo_file.write(data)

        old_photo = user.profile_photo
        try:
            with self.transaction():
                user.save(profile_photo=filename)
                self.audit("user.profile_photo_updated", "user", user.id)
        except Exception:
            _remove_photo_file(filename)
            raise
        if old_photo and old_photo != filename:
            _remove_photo_file(old_photo)
        self.flash_message("Your profile photo is saved.")
        return self.redirect_to("auth.profile_photo")


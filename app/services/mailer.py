"""Account emails: login details for new accounts, and notices when an admin adds someone to a class.

Added 17 Dec (US-07 / US-29). Only admins create accounts, so nobody can sign in until the admin
passes the temporary password on. These emails do that automatically:

- a new student or teacher gets their email, the temporary password and the sign-in link;
- a reset password is emailed to the account's owner;
- a student added to a class (or a teacher given one) gets a short notice, with no password.

Rules:
- Emails are sent only AFTER the database change is committed, so a rolled-back account never
  gets mail.
- Sending never blocks or undoes the admin's action. If it fails, the caller reports
  email_sent: false and the admin still sees the temporary password once, as before.
- The password goes only into the email body: never into the audit log or the app log.

MAIL_BACKEND picks how mail leaves (config.py):
  smtp    real SMTP server (MAIL_SERVER, ...), e.g. Gmail with an app password
  file    development: each email is written as a .eml file to MAIL_OUTBOX_DIR
  memory  tests: kept in app.extensions["mail_outbox"]
  off     nothing is sent (email_sent is false)
"""
import smtplib
import ssl
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import make_msgid
from pathlib import Path

from flask import current_app, has_request_context, request

ROLE_NAMES = {"student": "student", "teacher": "teacher", "admin": "administrator"}


# ---------- building the messages ----------

def login_url():
    """The sign-in page. APP_BASE_URL wins, so links are right behind a proxy."""
    base = current_app.config.get("APP_BASE_URL") or ""
    if not base and has_request_context():
        base = request.url_root
    return (base or "http://127.0.0.1:5000").rstrip("/") + "/login"


def class_label(school_class):
    return f"{school_class.name} – {school_class.section}"


def _one_line(text):
    """Header values can't hold line breaks (a teacher's class name is free text)."""
    return " ".join(str(text).split())


def _message(to_email, subject, body):
    message = EmailMessage()
    message["From"] = current_app.config.get("MAIL_FROM") or "CodeExam <no-reply@codeexam.local>"
    message["To"] = to_email
    message["Subject"] = _one_line(subject)
    message["Message-ID"] = make_msgid(domain="codeexam.local")
    message.set_content(body)
    return message


def account_message(user, temporary_password, *, reset=False, classes=()):
    """Login details for a new account, or for one whose password an admin reset."""
    role = ROLE_NAMES.get(user.role, user.role)
    if reset:
        subject = "Your CodeExam password was reset"
        opening = "An administrator has reset the password of your CodeExam account."
    else:
        subject = f"Your CodeExam {role} account"
        opening = f"An administrator has created a CodeExam {role} account for you."

    lines = [f"Hello {user.name},", "", opening]
    if classes:
        names = ", ".join(class_label(school_class) for school_class in classes)
        lines.append(f"You have been added to: {names}.")
    lines += [
        "",
        f"Sign in here: {login_url()}",
        f"Email: {user.email}",
        f"Temporary password: {temporary_password}",
        "",
        "When you sign in you will be asked to choose your own password.",
        "The temporary password stops working once you have done that.",
        "",
        "If you did not expect this email, please tell your school's CodeExam administrator.",
        "",
        "CodeExam",
    ]
    return _message(user.email, subject, "\n".join(lines))


def class_added_message(user, school_class):
    """A notice for an existing account: you are now in (or now teach) this class."""
    label = class_label(school_class)
    if user.role == "teacher":
        subject = f"You are teaching {label} on CodeExam"
        news = f"An administrator has made you the teacher of {label} on CodeExam."
        then = "Sign in to see the class and assign exams to it."
    else:
        subject = f"You have been added to {label} on CodeExam"
        news = f"An administrator has added you to the class {label} on CodeExam."
        then = "Sign in to see the exams for this class."
    body = "\n".join([
        f"Hello {user.name},", "", news, then, "",
        f"Sign in here: {login_url()}",
        f"Email: {user.email}",
        "Use the password you already have. If you have forgotten it, ask your administrator "
        "to reset it.",
        "", "CodeExam",
    ])
    return _message(user.email, subject, body)


# ---------- sending ----------

def send(message):
    """Send one email. Returns True if it was handed over, False otherwise. Never raises."""
    return send_all([message])[0]


def send_all(messages):
    """Send several emails over one connection. Returns one True/False per message."""
    messages = list(messages)
    if not messages:
        return []
    backend = (current_app.config.get("MAIL_BACKEND") or "off").lower()
    if backend == "smtp":
        return _send_smtp(messages)
    if backend == "file":
        return _send_file(messages)
    if backend == "memory":
        current_app.extensions.setdefault("mail_outbox", []).extend(messages)
        return [True] * len(messages)
    return [False] * len(messages)


def _send_smtp(messages):
    config = current_app.config
    host, port = config.get("MAIL_SERVER"), int(config.get("MAIL_PORT") or 587)
    timeout = float(config.get("MAIL_TIMEOUT") or 10)
    results = []
    if not host:
        current_app.logger.warning("MAIL_BACKEND is smtp but MAIL_SERVER is empty; no email sent.")
        return [False] * len(messages)
    try:
        context = ssl.create_default_context()
        if config.get("MAIL_USE_SSL"):
            server = smtplib.SMTP_SSL(host, port, timeout=timeout, context=context)
        else:
            server = smtplib.SMTP(host, port, timeout=timeout)
        with server:
            if config.get("MAIL_USE_TLS") and not config.get("MAIL_USE_SSL"):
                server.starttls(context=context)
            if config.get("MAIL_USERNAME"):
                server.login(config["MAIL_USERNAME"], config.get("MAIL_PASSWORD") or "")
            for message in messages:
                try:
                    server.send_message(message)
                    results.append(True)
                except smtplib.SMTPException as problem:
                    # Only the address and the error type: never the body (it holds a password).
                    current_app.logger.warning("Email to %s failed: %s",
                                               message["To"], type(problem).__name__)
                    results.append(False)
    except (OSError, smtplib.SMTPException) as problem:
        current_app.logger.warning("Could not send email through %s:%s: %s",
                                   host, port, type(problem).__name__)
    # Anything not reached (the connection failed or dropped) counts as not sent.
    return results + [False] * (len(messages) - len(results))


def _send_file(messages):
    """Development only: write each email to MAIL_OUTBOX_DIR so you can open it in a mail app."""
    folder = Path(current_app.config.get("MAIL_OUTBOX_DIR") or "instance/mail_outbox")
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        current_app.logger.warning("Could not create the mail outbox folder %s", folder)
        return [False] * len(messages)
    results = []
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    for number, message in enumerate(messages, start=1):
        safe_to = "".join(ch if ch.isalnum() or ch in "@._-" else "_" for ch in message["To"])
        try:
            (folder / f"{stamp}-{number:03d}-{safe_to}.eml").write_bytes(message.as_bytes())
            results.append(True)
        except OSError:
            results.append(False)
    current_app.logger.info("Wrote %d email(s) to %s", sum(results), folder)
    return results

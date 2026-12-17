"""Account emails (17 Dec): an admin's new student or teacher is emailed how to sign in.

Covers the four places an admin brings someone in (create user, reset password, roster upload,
add/move a student, create a class for a teacher), and the rules that make it safe: the email
goes out only after the commit, a failed email never undoes the change, and the password never
reaches the audit log.
"""
import json
import smtplib
from email import message_from_bytes
from io import BytesIO

import pytest

from app.models.user import User
from app.services import mailer
from tests.conftest import ADMIN, STUDENT, TEACHER

LOGIN_URL = "http://codeexam.test/login"      # APP_BASE_URL in conftest + /login


def body_of(message):
    return message.get_content()


@pytest.fixture
def new_class(client, login, user_id):
    """Usage:  class_id = new_class()  (logs in as the admin to create it)"""
    def create(name="CS200", section="A"):
        login(ADMIN)
        response = client.post("/api/classes", json={
            "name": name, "section": section, "teacher_id": user_id(TEACHER)})
        assert response.status_code == 201, response.get_json()
        return response.get_json()["id"]
    return create


def create_user(client, login, email="new.person@test.local", role="student"):
    login(ADMIN)
    response = client.post("/api/admin/users",
                           json={"name": "New Person", "email": email, "role": role})
    assert response.status_code == 201, response.get_json()
    return response.get_json()


def upload(client, class_id, text):
    return client.post(f"/api/classes/{class_id}/roster",
                       data={"file": (BytesIO(text.encode()), "roster.csv")},
                       content_type="multipart/form-data")


# ---------- admin creates an account ----------

def test_a_new_student_is_emailed_their_sign_in_details(client, login, outbox):
    body = create_user(client, login)
    assert body["email_sent"] is True

    [email] = outbox()
    assert email["To"] == "new.person@test.local"
    assert email["Subject"] == "Your CodeExam student account"
    text = body_of(email)
    assert "Hello New Person," in text
    assert LOGIN_URL in text
    assert "Email: new.person@test.local" in text
    assert f"Temporary password: {body['temporary_password']}" in text
    assert "choose your own password" in text


def test_a_new_teacher_is_emailed_too(client, login, outbox):
    create_user(client, login, email="new.teacher@test.local", role="teacher")
    [email] = outbox()
    assert email["To"] == "new.teacher@test.local"
    assert email["Subject"] == "Your CodeExam teacher account"


def test_the_emailed_password_signs_in_and_must_then_be_changed(client, login, outbox, app):
    create_user(client, login)
    text = body_of(outbox()[0])
    password = text.split("Temporary password: ", 1)[1].splitlines()[0]

    newcomer = app.test_client()
    signed_in = newcomer.post("/login", data={"email": "new.person@test.local",
                                              "password": password})
    assert signed_in.status_code == 302
    assert newcomer.get("/student/dashboard").headers["Location"].endswith("/account/password")


def test_the_password_never_reaches_the_audit_log(client, login, outbox, audit_rows):
    body = create_user(client, login)
    assert body["temporary_password"] not in json.dumps(audit_rows(), default=str)


def test_a_reset_password_is_emailed_to_the_owner(client, login, outbox, user_id):
    login(ADMIN)
    response = client.post(f"/api/admin/users/{user_id(STUDENT)}/reset-password")
    assert response.status_code == 200
    body = response.get_json()
    assert body["email_sent"] is True

    [email] = outbox()
    assert email["To"] == STUDENT["email"]
    assert email["Subject"] == "Your CodeExam password was reset"
    assert f"Temporary password: {body['temporary_password']}" in body_of(email)


def test_a_failed_create_sends_nothing(client, login, outbox):
    login(ADMIN)
    response = client.post("/api/admin/users",
                           json={"name": "Dup", "email": STUDENT["email"], "role": "student"})
    assert response.status_code == 400
    assert outbox() == []


def test_non_admins_cannot_create_accounts_or_trigger_emails(client, login, outbox):
    login(TEACHER)
    response = client.post("/api/admin/users",
                           json={"name": "X", "email": "x@test.local", "role": "student"})
    assert response.status_code == 403
    assert outbox() == []


# ---------- classes ----------

def test_creating_a_class_tells_its_teacher(client, new_class, outbox):
    new_class()
    [email] = outbox()
    assert email["To"] == TEACHER["email"]
    assert email["Subject"] == "You are teaching CS200 – A on CodeExam"
    text = body_of(email)
    assert LOGIN_URL in text
    assert "Temporary password" not in text


def test_roster_upload_emails_new_and_newly_added_students(client, new_class, outbox):
    class_id = new_class()
    before = len(outbox())
    roster = ("name,email\n"
              "New One,new1@test.local\n"
              "New Two,new2@test.local\n"
              f"{STUDENT['name']},{STUDENT['email']}\n"
              f"Test Teacher,{TEACHER['email']}\n")     # skipped: not a student
    body = upload(client, class_id, roster).get_json()

    assert body["emailed"] == 3
    assert all(account["email_sent"] is True for account in body["new_accounts"])
    sent = {email["To"]: email for email in outbox()[before:]}
    assert set(sent) == {"new1@test.local", "new2@test.local", STUDENT["email"]}

    welcome = body_of(sent["new1@test.local"])
    password = next(a["temporary_password"] for a in body["new_accounts"]
                    if a["email"] == "new1@test.local")
    assert f"Temporary password: {password}" in welcome
    assert "You have been added to: CS200 – A." in welcome

    notice = sent[STUDENT["email"]]
    assert notice["Subject"] == "You have been added to CS200 – A on CodeExam"
    assert "Temporary password" not in body_of(notice)


def test_uploading_the_same_roster_again_sends_no_more_emails(client, new_class, outbox):
    class_id = new_class()
    roster = f"name,email\nNew One,new1@test.local\n{STUDENT['name']},{STUDENT['email']}\n"
    upload(client, class_id, roster)
    before = len(outbox())

    again = upload(client, class_id, roster).get_json()
    assert again["emailed"] == 0
    assert len(outbox()) == before


def test_adding_a_student_emails_them_once(client, new_class, outbox, user_id):
    class_id = new_class()
    before = len(outbox())
    first = client.post(f"/api/classes/{class_id}/students",
                        json={"student_id": user_id(STUDENT)}).get_json()
    assert first["email_sent"] is True
    assert [email["To"] for email in outbox()[before:]] == [STUDENT["email"]]

    second = client.post(f"/api/classes/{class_id}/students",
                         json={"student_id": user_id(STUDENT)}).get_json()
    assert second["email_sent"] is False
    assert len(outbox()) == before + 1


def test_moving_a_student_emails_them_about_the_new_class(client, new_class, outbox, user_id):
    from_id = new_class("CS200", "A")
    to_id = new_class("CS200", "B")
    client.post(f"/api/classes/{from_id}/students", json={"student_id": user_id(STUDENT)})
    before = len(outbox())

    response = client.post(f"/api/classes/{from_id}/students/{user_id(STUDENT)}/move",
                           json={"to_class_id": to_id})
    assert response.status_code == 200
    assert response.get_json()["email_sent"] is True
    [email] = outbox()[before:]
    assert email["Subject"] == "You have been added to CS200 – B on CodeExam"


# ---------- when email can't be sent ----------

def test_an_smtp_failure_still_creates_the_account(client, login, app, monkeypatch):
    def refuse(*args, **kwargs):
        raise OSError("connection refused")

    monkeypatch.setattr(mailer.smtplib, "SMTP", refuse)
    app.config.update(MAIL_BACKEND="smtp", MAIL_SERVER="smtp.example.invalid")

    body = create_user(client, login)
    assert body["email_sent"] is False
    assert body["temporary_password"]              # the admin can still pass it on
    with app.app_context():
        assert User.find_by_email("new.person@test.local") is not None


def test_mail_off_sends_nothing(client, login, app):
    app.config.update(MAIL_BACKEND="off")
    assert create_user(client, login)["email_sent"] is False


def test_roster_marks_each_unsent_email(client, new_class, app):
    class_id = new_class()
    app.config.update(MAIL_BACKEND="off")
    body = upload(client, class_id, "name,email\nNew One,new1@test.local\n").get_json()
    assert body["emailed"] == 0
    assert body["new_accounts"][0]["email_sent"] is False


# ---------- the backends ----------

class FakeSMTP:
    """Records what the mailer does with a real SMTP connection."""
    connections = []

    def __init__(self, host, port, timeout=None):
        self.host, self.port, self.calls, self.sent = host, port, [], []
        FakeSMTP.connections.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self, context=None):
        self.calls.append("starttls")

    def login(self, username, password):
        self.calls.append(("login", username))

    def send_message(self, message):
        if message["To"] == "bounce@test.local":
            raise smtplib.SMTPRecipientsRefused({message["To"]: (550, b"no such user")})
        self.sent.append(message["To"])


def test_smtp_sends_a_whole_roster_over_one_connection(client, new_class, app, monkeypatch):
    class_id = new_class()
    FakeSMTP.connections = []
    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    app.config.update(MAIL_BACKEND="smtp", MAIL_SERVER="smtp.example.com", MAIL_PORT=587,
                      MAIL_USE_TLS=True, MAIL_USE_SSL=False,
                      MAIL_USERNAME="mailer@example.com", MAIL_PASSWORD="app-password")

    roster = "name,email\nA One,a1@test.local\nBounce,bounce@test.local\nC Three,c3@test.local\n"
    body = upload(client, class_id, roster).get_json()

    [connection] = FakeSMTP.connections
    assert (connection.host, connection.port) == ("smtp.example.com", 587)
    assert connection.calls == ["starttls", ("login", "mailer@example.com")]
    assert connection.sent == ["a1@test.local", "c3@test.local"]
    sent = {a["email"]: a["email_sent"] for a in body["new_accounts"]}
    assert sent == {"a1@test.local": True, "bounce@test.local": False, "c3@test.local": True}
    assert body["emailed"] == 2


def test_file_backend_writes_a_readable_eml(client, login, app, tmp_path):
    app.config.update(MAIL_BACKEND="file", MAIL_OUTBOX_DIR=str(tmp_path / "outbox"))
    body = create_user(client, login)
    assert body["email_sent"] is True

    [saved] = list((tmp_path / "outbox").glob("*.eml"))
    email = message_from_bytes(saved.read_bytes())
    assert email["To"] == "new.person@test.local"
    assert body["temporary_password"] in email.get_payload(decode=True).decode()


def test_subjects_never_carry_line_breaks(app):
    class Odd:
        name, section = "CS200\r\nBcc: someone@evil.test", "A"

    with app.test_request_context():
        student = User(1, "Sam", "sam@test.local", "", "student", True)
        message = mailer.class_added_message(student, Odd())
    assert "\n" not in message["Subject"] and "\r" not in message["Subject"]
    assert message["Bcc"] is None

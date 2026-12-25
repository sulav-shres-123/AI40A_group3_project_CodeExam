"""US-29: the admin's Users page, and a real new teacher and student signing in for the first time.

The admin types a name, an email and a role; the server makes the temporary password and
emails it. The person signs in with their email and that password, must choose their own, and
then lands on the dashboard of their role.
"""
from io import BytesIO

import pytest

from tests.conftest import ADMIN, STUDENT, TEACHER

NEW_PASSWORD = "my-own-pass-42"


def admin_creates(client, login, name, email, role):
    login(ADMIN)
    response = client.post("/api/admin/users", json={"name": name, "email": email, "role": role})
    assert response.status_code == 201, response.get_json()
    return response.get_json()


def first_sign_in(app, email, temporary_password):
    """Sign in with the temporary password and choose a new one. Returns the signed-in client."""
    person = app.test_client()
    assert person.post("/login", data={"email": email,
                                       "password": temporary_password}).status_code == 302
    # Until they choose their own password, every page sends them to the set-password page.
    assert person.get("/").headers["Location"].endswith("/account/password")
    changed = person.post("/account/password", data={
        "current_password": temporary_password,
        "new_password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD})
    assert changed.status_code == 302
    return person


# ---------- the page ----------

def test_admin_gets_the_add_a_person_form(client, login):
    login(ADMIN)
    page = client.get("/admin/users")
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert 'id="addUser"' in html
    assert '<option value="student">Student</option>' in html
    assert '<option value="teacher">Teacher</option>' in html
    assert "js/admin_users.js" in html


@pytest.mark.parametrize("person", [TEACHER, STUDENT])
def test_only_admins_can_open_it(client, login, person):
    login(person)
    assert client.get("/admin/users").status_code == 403


def test_the_admin_lands_on_the_dashboard(client, login):
    login(ADMIN)
    assert client.get("/").headers["Location"].endswith("/admin/dashboard")


def test_the_page_script_is_served(client):
    script = client.get("/static/js/admin_users.js")
    assert script.status_code == 200
    assert b"/api/admin/users" in script.data


# ---------- a real teacher and a real student ----------

def test_a_new_teacher_signs_in_and_gets_the_teacher_dashboard(app, client, login, outbox):
    body = admin_creates(client, login, "Ram Thapa", "ram.thapa@school.edu", "teacher")
    assert body["user"]["role"] == "teacher"
    assert body["email_sent"] is True
    assert outbox()[-1]["To"] == "ram.thapa@school.edu"

    teacher = first_sign_in(app, "ram.thapa@school.edu", body["temporary_password"])
    assert teacher.get("/").headers["Location"].endswith("/teacher/dashboard")
    assert teacher.get("/teacher/dashboard").status_code == 200
    assert teacher.get("/student/dashboard").status_code == 403


def test_a_new_student_signs_in_and_sees_their_class(app, client, login, user_id):
    body = admin_creates(client, login, "Sita Sharma", "sita.sharma@school.edu", "student")
    school_class = client.post("/api/classes", json={
        "name": "CS200", "section": "A", "teacher_id": user_id(TEACHER)}).get_json()
    assert client.post(f"/api/classes/{school_class['id']}/students",
                       json={"student_id": body["user"]["id"]}).status_code == 200

    student = first_sign_in(app, "sita.sharma@school.edu", body["temporary_password"])
    assert student.get("/").headers["Location"].endswith("/student/dashboard")
    assert student.get("/student/dashboard").status_code == 200
    assert student.get("/teacher/dashboard").status_code == 403
    overview = student.get("/api/student/overview").get_json()
    assert overview["courses"] == [{"code": "CS200 – A", "teacher": TEACHER["name"]}]


def test_the_temporary_password_stops_working_once_changed(app, client, login):
    body = admin_creates(client, login, "Sita Sharma", "sita.sharma@school.edu", "student")
    first_sign_in(app, "sita.sharma@school.edu", body["temporary_password"])

    again = app.test_client()
    refused = again.post("/login", data={"email": "sita.sharma@school.edu",
                                         "password": body["temporary_password"]})
    assert refused.status_code == 401
    signed_in = again.post("/login", data={"email": "sita.sharma@school.edu",
                                           "password": NEW_PASSWORD})
    assert signed_in.status_code == 302


def test_a_roster_student_can_sign_in_with_the_emailed_password(app, client, login, user_id,
                                                                 outbox):
    login(ADMIN)
    school_class = client.post("/api/classes", json={
        "name": "CS200", "section": "A", "teacher_id": user_id(TEACHER)}).get_json()
    upload = client.post(f"/api/classes/{school_class['id']}/roster",
                         data={"file": (BytesIO(b"name,email\nHari Rai,hari.rai@school.edu\n"),
                                        "roster.csv")},
                         content_type="multipart/form-data").get_json()
    [account] = upload["new_accounts"]
    emailed = outbox()[-1]
    assert emailed["To"] == "hari.rai@school.edu"
    assert account["temporary_password"] in emailed.get_content()

    student = first_sign_in(app, "hari.rai@school.edu", account["temporary_password"])
    assert student.get("/student/dashboard").status_code == 200

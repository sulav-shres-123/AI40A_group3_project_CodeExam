"""Accounts (US-01, US-11, US-29, changed 1 Dec): only admins create accounts, a new account
gets a temporary password, and the user must set their own before using the app."""
import pytest

from app.models.user import User
from tests.conftest import ADMIN, STUDENT, TEACHER

NEW_TEACHER = {"name": "New Teacher", "email": "new.teacher@test.local", "role": "teacher"}


def log_in(client, email, password):
    return client.post("/login", data={"email": email, "password": password})


@pytest.fixture
def admin(client, login):
    """The shared client, logged in as the admin."""
    login(ADMIN)
    return client


@pytest.fixture
def new_teacher(admin):
    """An admin creates a teacher. Returns (user dict, temporary password)."""
    response = admin.post("/api/admin/users", json=NEW_TEACHER)
    assert response.status_code == 201, response.get_json()
    body = response.get_json()
    return body["user"], body["temporary_password"]


def set_password(client, current, new, confirm=None):
    return client.post("/account/password", data={
        "current_password": current, "new_password": new,
        "confirm_password": new if confirm is None else confirm})


# ---------- admin creates a user ----------

def test_admin_creates_a_teacher_with_a_temporary_password(app, new_teacher, audit_rows,
                                                           user_id):
    user, temporary = new_teacher
    assert user["email"] == NEW_TEACHER["email"]
    assert user["role"] == "teacher"
    assert user["active"] is True
    assert "password_hash" not in user
    assert len(temporary) >= 12

    with app.app_context():
        stored = User.find_by_id(user["id"])
        assert stored.must_change_password is True
        assert stored.password_hash != temporary          # only the hash is stored
        assert stored.check_password(temporary)

    row = audit_rows()[-1]
    assert row["action"] == "user.created"
    assert row["actor_id"] == user_id(ADMIN)
    assert row["target_id"] == user["id"]
    assert row["details"] == {"role": "teacher"}


def test_temporary_password_is_never_readable_again(admin, new_teacher, audit_rows):
    _, temporary = new_teacher
    assert temporary.encode() not in admin.get("/api/admin/users").data
    assert temporary.encode() not in admin.get("/api/admin/audit-log").data
    assert all("password" not in str(row["details"]).lower() for row in audit_rows())


@pytest.mark.parametrize("body,field", [
    ({"email": "a@test.local", "role": "teacher"}, "name"),
    ({"name": "   ", "email": "a@test.local", "role": "teacher"}, "name"),
    ({"name": "x" * 121, "email": "a@test.local", "role": "teacher"}, "name"),
    ({"name": "A", "role": "teacher"}, "email"),
    ({"name": "A", "email": "not-an-email", "role": "teacher"}, "email"),
    ({"name": "A", "email": "a@test.local"}, "role"),
    ({"name": "A", "email": "a@test.local", "role": "superuser"}, "role"),
])
def test_create_user_rejects_bad_input(admin, body, field):
    response = admin.post("/api/admin/users", json=body)
    assert response.status_code == 400
    assert field in response.get_json()["fields"]


@pytest.mark.parametrize("email", [TEACHER["email"], "Teacher@Test.Local", " TEACHER@test.local "])
def test_create_user_rejects_a_duplicate_email(admin, email, audit_rows):
    response = admin.post("/api/admin/users",
                          json={"name": "Copy", "email": email, "role": "teacher"})
    assert response.status_code == 400
    assert "email" in response.get_json()["fields"]
    assert audit_rows() == []


def test_create_user_rejects_non_json(admin):
    response = admin.post("/api/admin/users", data="x", content_type="application/json")
    assert response.status_code == 400


# ---------- first login with the temporary password ----------

def test_new_teacher_must_set_a_password_before_using_the_app(app, new_teacher):
    user, temporary = new_teacher
    teacher = app.test_client()

    response = log_in(teacher, user["email"], temporary)
    assert response.status_code == 302

    page = teacher.get("/teacher/dashboard")
    assert page.status_code == 302
    assert page.headers["Location"].endswith("/account/password")
    assert teacher.get("/").headers["Location"].endswith("/account/password")

    api = teacher.get("/api/classes")
    assert api.status_code == 403
    assert api.get_json()["error"] == "password_change_required"

    form = teacher.get("/account/password")
    assert form.status_code == 200
    assert b"temporary password" in form.data

    saved = set_password(teacher, temporary, "my-own-password-1")
    assert saved.status_code == 302
    assert teacher.get("/teacher/dashboard").status_code == 200
    assert teacher.get("/api/classes").status_code == 200

    with app.app_context():
        stored = User.find_by_id(user["id"])
        assert stored.must_change_password is False
        assert stored.check_password("my-own-password-1")
        assert not stored.check_password(temporary)


def test_flagged_user_can_still_log_out(app, new_teacher):
    user, temporary = new_teacher
    teacher = app.test_client()
    log_in(teacher, user["email"], temporary)
    response = teacher.post("/logout")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_password_change_is_audited_without_the_password(app, new_teacher, audit_rows):
    user, temporary = new_teacher
    teacher = app.test_client()
    log_in(teacher, user["email"], temporary)
    set_password(teacher, temporary, "my-own-password-1")
    row = audit_rows()[-1]
    assert row["action"] == "user.password_changed"
    assert row["actor_id"] == user["id"]
    assert row["details"] is None


@pytest.mark.parametrize("current,new,confirm,field", [
    ("wrong-password", "my-own-password-1", None, "current_password"),
    (None, "short7c", None, "new_password"),
    (None, None, None, "new_password"),                      # same as the current one
    (None, "my-own-password-1", "something-else-1", "confirm_password"),
])
def test_bad_new_password_is_rejected(app, new_teacher, current, new, confirm, field):
    user, temporary = new_teacher
    teacher = app.test_client()
    log_in(teacher, user["email"], temporary)

    response = set_password(teacher, current or temporary, new or temporary, confirm)
    assert response.status_code == 400
    assert b"form-error" in response.data
    assert temporary.encode() not in response.data            # never echo a password
    with app.app_context():
        assert User.find_by_id(user["id"]).must_change_password is True


def test_change_password_needs_login(client):
    response = client.get("/account/password")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_a_normal_user_can_change_their_password_too(client, login, app):
    login(STUDENT)
    response = set_password(client, STUDENT["password"], "student-new-pass-2")
    assert response.status_code == 302
    with app.app_context():
        assert User.find_by_email(STUDENT["email"]).check_password("student-new-pass-2")


# ---------- edit name and email ----------

def test_admin_edits_name_and_email(admin, user_id, audit_rows):
    teacher = user_id(TEACHER)
    response = admin.patch(f"/api/admin/users/{teacher}",
                           json={"name": " Renamed Teacher ", "email": "Renamed@Test.Local"})
    assert response.status_code == 200
    body = response.get_json()
    assert body["name"] == "Renamed Teacher"
    assert body["email"] == "renamed@test.local"

    row = audit_rows()[-1]
    assert row["action"] == "user.updated"
    assert row["details"] == {
        "from": {"name": TEACHER["name"], "email": TEACHER["email"]},
        "to": {"name": "Renamed Teacher", "email": "renamed@test.local"}}


def test_edit_audits_only_the_changed_field(admin, user_id, audit_rows):
    admin.patch(f"/api/admin/users/{user_id(TEACHER)}", json={"name": "Only Name"})
    assert audit_rows()[-1]["details"] == {"from": {"name": TEACHER["name"]},
                                           "to": {"name": "Only Name"}}


def test_saving_the_same_email_is_not_a_duplicate(admin, user_id, audit_rows):
    response = admin.patch(f"/api/admin/users/{user_id(TEACHER)}",
                           json={"email": TEACHER["email"].upper()})
    assert response.status_code == 200
    assert audit_rows() == []


@pytest.mark.parametrize("body,field", [
    ({"email": STUDENT["email"]}, "email"),
    ({"email": "Student@Test.Local"}, "email"),
    ({"email": "nope"}, "email"),
    ({"name": ""}, "name"),
])
def test_edit_rejects_bad_name_or_email(admin, user_id, body, field):
    response = admin.patch(f"/api/admin/users/{user_id(TEACHER)}", json=body)
    assert response.status_code == 400
    assert field in response.get_json()["fields"]


def test_edited_user_logs_in_with_the_new_email(admin, app, user_id):
    admin.patch(f"/api/admin/users/{user_id(TEACHER)}", json={"email": "moved@test.local"})
    other = app.test_client()
    assert log_in(other, "moved@test.local", TEACHER["password"]).status_code == 302
    assert log_in(other, TEACHER["email"], TEACHER["password"]).status_code == 401


# ---------- reset a password ----------

def test_admin_resets_a_password(admin, app, user_id, audit_rows):
    student = user_id(STUDENT)
    response = admin.post(f"/api/admin/users/{student}/reset-password")
    assert response.status_code == 200
    temporary = response.get_json()["temporary_password"]

    with app.app_context():
        stored = User.find_by_id(student)
        assert stored.must_change_password is True
        assert stored.check_password(temporary)
        assert not stored.check_password(STUDENT["password"])

    row = audit_rows()[-1]
    assert row["action"] == "user.password_reset"
    assert row["target_id"] == student
    assert row["details"] is None

    student_client = app.test_client()
    log_in(student_client, STUDENT["email"], temporary)
    assert student_client.get("/student/dashboard").headers["Location"].endswith(
        "/account/password")


def test_admin_cannot_reset_their_own_password(admin, user_id, audit_rows):
    response = admin.post(f"/api/admin/users/{user_id(ADMIN)}/reset-password")
    assert response.status_code == 409
    assert audit_rows() == []


def test_reset_password_for_a_missing_user_is_404(admin):
    assert admin.post("/api/admin/users/99999/reset-password").status_code == 404


# ---------- move a student between classes ----------

@pytest.fixture
def two_classes(admin, user_id):
    teacher = user_id(TEACHER)
    a = admin.post("/api/classes", json={"name": "CS200", "section": "A", "teacher_id": teacher})
    b = admin.post("/api/classes", json={"name": "CS200", "section": "B", "teacher_id": teacher})
    a_id, b_id = a.get_json()["id"], b.get_json()["id"]
    admin.post(f"/api/classes/{a_id}/students", json={"student_id": user_id(STUDENT)})
    return a_id, b_id


def test_move_student_between_classes(admin, two_classes, user_id, audit_rows):
    a_id, b_id = two_classes
    student = user_id(STUDENT)
    before = len(audit_rows())

    response = admin.post(f"/api/classes/{a_id}/students/{student}/move",
                          json={"to_class_id": b_id})
    assert response.status_code == 200
    assert [s["id"] for s in response.get_json()["students"]] == [student]
    assert admin.get(f"/api/classes/{a_id}").get_json()["students"] == []
    assert [s["id"] for s in admin.get(f"/api/classes/{b_id}").get_json()["students"]] == [student]

    rows = audit_rows()
    assert len(rows) == before + 1
    assert rows[-1]["action"] == "class.student_moved"
    assert rows[-1]["details"] == {"student_id": student, "from": a_id, "to": b_id}


def test_move_a_student_who_is_not_in_the_class_is_404(admin, two_classes, user_id):
    a_id, b_id = two_classes
    response = admin.post(f"/api/classes/{b_id}/students/{user_id(STUDENT)}/move",
                          json={"to_class_id": a_id})
    assert response.status_code == 404


def test_move_to_a_missing_class_is_404(admin, two_classes, user_id):
    a_id, _ = two_classes
    response = admin.post(f"/api/classes/{a_id}/students/{user_id(STUDENT)}/move",
                          json={"to_class_id": 99999})
    assert response.status_code == 404


@pytest.mark.parametrize("body", [{}, {"to_class_id": "abc"}])
def test_move_needs_a_target_class(admin, two_classes, user_id, body):
    a_id, _ = two_classes
    response = admin.post(f"/api/classes/{a_id}/students/{user_id(STUDENT)}/move", json=body)
    assert response.status_code == 400
    assert "to_class_id" in response.get_json()["fields"]


def test_move_to_the_same_class_is_rejected(admin, two_classes, user_id):
    a_id, _ = two_classes
    response = admin.post(f"/api/classes/{a_id}/students/{user_id(STUDENT)}/move",
                          json={"to_class_id": a_id})
    assert response.status_code == 400


# ---------- who may use the new admin routes ----------

NEW_ADMIN_ROUTES = [
    ("post", "/api/admin/users", {"name": "X", "email": "x@test.local", "role": "student"}),
    ("patch", "/api/admin/users/1", {"name": "X"}),
    ("post", "/api/admin/users/2/reset-password", None),
    ("post", "/api/classes/1/students/2/move", {"to_class_id": 2}),
]


@pytest.mark.parametrize("method,url,body", NEW_ADMIN_ROUTES)
@pytest.mark.parametrize("person", [TEACHER, STUDENT])
def test_new_admin_routes_refuse_teachers_and_students(client, login, person, method, url, body):
    login(person)
    assert getattr(client, method)(url, json=body).status_code == 403


@pytest.mark.parametrize("method,url,body", NEW_ADMIN_ROUTES)
def test_new_admin_routes_refuse_visitors(client, method, url, body):
    response = getattr(client, method)(url, json=body)
    assert response.status_code == 401
    assert response.get_json()["error"] == "login_required"


# ---------- no public sign-up ----------

@pytest.mark.parametrize("method", ["get", "post"])
def test_there_is_no_register_page(client, method):
    response = getattr(client, method)("/register", data={
        "name": "Stranger", "email": "stranger@test.local", "password": "stranger-pass-1"})
    assert response.status_code == 404


def test_login_page_has_no_sign_up_link(client):
    page = client.get("/login").data.lower()
    assert b"/register" not in page
    assert b"sign up" not in page

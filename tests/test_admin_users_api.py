"""US-29: an admin manages users and roles; every change is audited."""
import pytest

from tests.conftest import ADMIN, STUDENT, TEACHER

ADMIN_ROUTES = [
    ("get", "/api/admin/users", None),
    ("patch", "/api/admin/users/1", {"role": "teacher"}),
    ("get", "/api/admin/audit-log", None),
]


# ---------- who may use the admin API ----------

@pytest.mark.parametrize("method,url,body", ADMIN_ROUTES)
@pytest.mark.parametrize("person", [TEACHER, STUDENT])
def test_admin_routes_refuse_teachers_and_students(client, login, person, method, url, body):
    login(person)
    response = getattr(client, method)(url, json=body)
    assert response.status_code == 403


@pytest.mark.parametrize("method,url,body", ADMIN_ROUTES)
def test_admin_routes_refuse_visitors(client, method, url, body):
    response = getattr(client, method)(url, json=body)
    assert response.status_code == 401
    assert response.get_json()["error"] == "login_required"


@pytest.mark.parametrize("url", ["/admin/users", "/admin/classes"])
def test_admin_pages_refuse_teachers_students_and_visitors(client, login, url):
    response = client.get(url)
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]
    for person in (TEACHER, STUDENT):
        login(person)
        assert client.get(url).status_code == 403


# ---------- list users ----------

def test_user_list_shows_classes_and_temporary_password_state(app, client, login, user_id):
    from app.models.school_class import SchoolClass
    from app.models.user import User

    with app.app_context():
        school_class = SchoolClass.create("CS200", "A", user_id(TEACHER))
        school_class.add_student(user_id(STUDENT))
        User.find_by_id(user_id(STUDENT)).save(must_change_password=1)

    login(ADMIN)
    users = {u["email"]: u for u in client.get("/api/admin/users").get_json()}
    assert users[STUDENT["email"]]["classes"] == ["CS200 A"]
    assert users[TEACHER["email"]]["classes"] == ["CS200 A"]
    assert users[ADMIN["email"]]["classes"] == []
    assert users[STUDENT["email"]]["first_login_pending"] is True
    assert users[TEACHER["email"]]["first_login_pending"] is False


def test_admin_lists_users_without_password_hash(client, login):
    login(ADMIN)
    response = client.get("/api/admin/users")
    assert response.status_code == 200
    users = response.get_json()
    assert {u["email"] for u in users} >= {ADMIN["email"], TEACHER["email"], STUDENT["email"]}
    for user in users:
        assert set(user) == {"id", "name", "email", "role", "active", "classes",
                             "first_login_pending"}
    assert b"password" not in response.data
    assert b"pbkdf2" not in response.data and b"scrypt" not in response.data


# ---------- change role ----------

def test_role_change_is_saved_and_audited(client, login, user_id, audit_rows):
    login(ADMIN)
    student = user_id(STUDENT)
    response = client.patch(f"/api/admin/users/{student}", json={"role": "teacher"})
    assert response.status_code == 200
    assert response.get_json()["role"] == "teacher"
    assert "password_hash" not in response.get_json()

    rows = audit_rows()
    assert len(rows) == 1
    row = rows[0]
    assert row["action"] == "user.role_changed"
    assert row["actor_id"] == user_id(ADMIN)
    assert row["target_type"] == "user"
    assert row["target_id"] == student
    assert row["details"] == {"from": "student", "to": "teacher"}


def test_same_role_again_changes_nothing_and_writes_no_audit(client, login, user_id, audit_rows):
    login(ADMIN)
    response = client.patch(f"/api/admin/users/{user_id(TEACHER)}", json={"role": "teacher"})
    assert response.status_code == 200
    assert audit_rows() == []


@pytest.mark.parametrize("body,field", [
    ({"role": "superuser"}, "role"),
    ({"role": None}, "role"),
    ({"active": "no"}, "active"),
    ({"active": 0}, "active"),
])
def test_bad_values_are_rejected(client, login, user_id, body, field):
    login(ADMIN)
    response = client.patch(f"/api/admin/users/{user_id(STUDENT)}", json=body)
    assert response.status_code == 400
    assert field in response.get_json()["fields"]


def test_empty_patch_is_rejected(client, login, user_id):
    login(ADMIN)
    assert client.patch(f"/api/admin/users/{user_id(STUDENT)}", json={}).status_code == 400


def test_non_json_patch_is_rejected(client, login, user_id):
    login(ADMIN)
    response = client.patch(f"/api/admin/users/{user_id(STUDENT)}", data="not json",
                            content_type="application/json")
    assert response.status_code == 400


def test_missing_user_is_404(client, login):
    login(ADMIN)
    assert client.patch("/api/admin/users/99999", json={"role": "teacher"}).status_code == 404


# ---------- activate / deactivate ----------

def test_deactivated_user_can_no_longer_log_in(client, login, user_id, audit_rows):
    login(ADMIN)
    teacher = user_id(TEACHER)
    response = client.patch(f"/api/admin/users/{teacher}", json={"active": False})
    assert response.status_code == 200
    assert response.get_json()["active"] is False
    assert audit_rows()[-1]["action"] == "user.deactivated"
    assert audit_rows()[-1]["target_id"] == teacher

    refused = login(TEACHER)
    assert refused.status_code == 403
    assert b"This account has been deactivated." in refused.data


def test_reactivated_user_can_log_in_again(client, login, user_id, audit_rows):
    login(ADMIN)
    teacher = user_id(TEACHER)
    client.patch(f"/api/admin/users/{teacher}", json={"active": False})
    client.patch(f"/api/admin/users/{teacher}", json={"active": True})
    assert [r["action"] for r in audit_rows()] == ["user.deactivated", "user.activated"]
    assert login(TEACHER).status_code == 302


def test_deactivation_logs_out_a_user_who_is_already_logged_in(app, user_id):
    teacher_client = app.test_client()
    teacher_client.post("/login", data={"email": TEACHER["email"],
                                        "password": TEACHER["password"]})
    assert teacher_client.get("/api/classes").status_code == 200

    admin_client = app.test_client()
    admin_client.post("/login", data={"email": ADMIN["email"], "password": ADMIN["password"]})
    admin_client.patch(f"/api/admin/users/{user_id(TEACHER)}", json={"active": False})

    assert teacher_client.get("/api/classes").status_code == 401


def test_role_and_active_in_one_request_write_two_audit_rows(client, login, user_id, audit_rows):
    login(ADMIN)
    response = client.patch(f"/api/admin/users/{user_id(STUDENT)}",
                            json={"role": "teacher", "active": False})
    assert response.status_code == 200
    assert [r["action"] for r in audit_rows()] == ["user.role_changed", "user.deactivated"]


# ---------- an admin can't lock themselves out ----------

def test_admin_cannot_deactivate_themselves(client, login, user_id, audit_rows):
    login(ADMIN)
    response = client.patch(f"/api/admin/users/{user_id(ADMIN)}", json={"active": False})
    assert response.status_code == 409
    assert audit_rows() == []
    assert client.get("/api/admin/users").status_code == 200   # still an active admin


def test_admin_cannot_remove_their_own_admin_role(client, login, user_id, audit_rows):
    login(ADMIN)
    response = client.patch(f"/api/admin/users/{user_id(ADMIN)}", json={"role": "teacher"})
    assert response.status_code == 409
    assert audit_rows() == []
    assert client.get("/api/admin/users").status_code == 200


def test_admin_can_change_another_admin(client, login, make_user, audit_rows):
    other_admin = make_user("admin")
    login(ADMIN)
    response = client.patch(f"/api/admin/users/{other_admin}", json={"role": "teacher"})
    assert response.status_code == 200
    assert audit_rows()[-1]["details"] == {"from": "admin", "to": "teacher"}


def test_change_and_audit_row_roll_back_together(app, user_id):
    """A nested transaction() joins the outer one, so a failure undoes both."""
    from app.database import get_db
    from app.models.audit_log import AuditLog
    from app.models.user import User

    student = user_id(STUDENT)
    with app.app_context():
        with pytest.raises(RuntimeError):
            with get_db().transaction():
                User.find_by_id(student).set_role("teacher")       # commits on its own...
                AuditLog.write(None, "user.role_changed", "user", student)
                raise RuntimeError("boom")                          # ...unless it is nested
    with app.app_context():
        assert User.find_by_id(student).role == "student"
        assert AuditLog.list_recent(10) == []


# ---------- audit log ----------

def test_audit_log_lists_latest_first_and_respects_limit(client, login, user_id):
    login(ADMIN)
    student = user_id(STUDENT)
    client.patch(f"/api/admin/users/{student}", json={"role": "teacher"})
    client.patch(f"/api/admin/users/{student}", json={"role": "student"})
    client.patch(f"/api/admin/users/{student}", json={"active": False})

    rows = client.get("/api/admin/audit-log").get_json()
    assert [r["action"] for r in rows] == [
        "user.deactivated", "user.role_changed", "user.role_changed"]
    assert rows[0]["created_at"]

    limited = client.get("/api/admin/audit-log?limit=1").get_json()
    assert len(limited) == 1
    assert limited[0]["action"] == "user.deactivated"


@pytest.mark.parametrize("limit", ["0", "-1", "abc", "100000"])
def test_audit_log_rejects_a_bad_limit(client, login, limit):
    login(ADMIN)
    assert client.get(f"/api/admin/audit-log?limit={limit}").status_code == 400


def test_audit_log_has_no_update_or_delete_routes(client, login):
    login(ADMIN)
    assert client.delete("/api/admin/audit-log").status_code == 405
    assert client.patch("/api/admin/audit-log", json={}).status_code == 405


def test_audit_log_model_refuses_every_update_and_delete():
    """Append-only. AuditLog inherits save(), update() and delete() from BaseModel like every
    model, so instead of checking the names are missing, check that each one refuses."""
    from app.models.audit_log import AuditLog
    row = AuditLog(1, 1, "user.created", "user", 1, None, None)
    for change in (lambda: row.save(action="changed"),
                   lambda: row.update(action="changed"),
                   lambda: AuditLog.delete(1)):
        with pytest.raises(PermissionError):
            change()
    # No other update/delete method of its own: only the refusing override.
    own = [name for name in vars(AuditLog) if "update" in name.lower() or "delete" in name.lower()]
    assert own == ["delete"]


# ---------- pages ----------

def test_admin_users_page_lists_users_escaped(client, login, make_user, app):
    from app.models.user import User
    with app.app_context():
        User.create("<script>alert(1)</script>", "xss@test.local", "xss-pass-1", "student")
    login(ADMIN)
    page = client.get("/admin/users")
    assert page.status_code == 200
    assert b"<h1>Users</h1>" in page.data
    assert TEACHER["email"].encode() in page.data
    assert b"<script>alert(1)</script>" not in page.data
    assert b"&lt;script&gt;alert(1)&lt;/script&gt;" in page.data

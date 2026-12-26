"""US-29: an admin manages classes, sections and who is in them; teachers see their own."""
from datetime import datetime

import pytest

from app.models.homework_assignment import HomeworkAssignment

from tests.conftest import ADMIN, STUDENT, TEACHER


@pytest.fixture
def new_class(client, login, user_id):
    """Usage in a test:  class_id = new_class()  (logs in as the admin to create it)"""
    def create(name="CS200", section="A", teacher_id=None):
        login(ADMIN)
        response = client.post("/api/classes", json={
            "name": name, "section": section,
            "teacher_id": teacher_id or user_id(TEACHER)})
        assert response.status_code == 201, response.get_json()
        return response.get_json()["id"]
    return create


ADMIN_ONLY_ROUTES = [
    ("post", "/api/classes", {"name": "CS200", "section": "A", "teacher_id": 1}),
    ("delete", "/api/classes/1", None),
    ("post", "/api/classes/1/students", {"student_id": 2}),
    ("delete", "/api/classes/1/students/2", None),
]


# ---------- who may use the class API ----------

@pytest.mark.parametrize("method,url,body", ADMIN_ONLY_ROUTES)
@pytest.mark.parametrize("person", [TEACHER, STUDENT])
def test_admin_only_class_routes_refuse_teachers_and_students(client, login, new_class,
                                                              person, method, url, body):
    new_class()
    login(person)
    assert getattr(client, method)(url, json=body).status_code == 403


@pytest.mark.parametrize("method,url,body", ADMIN_ONLY_ROUTES + [
    ("get", "/api/classes", None),
    ("get", "/api/classes/1", None),
])
def test_class_routes_refuse_visitors(client, method, url, body):
    response = getattr(client, method)(url, json=body)
    assert response.status_code == 401
    assert response.get_json()["error"] == "login_required"


@pytest.mark.parametrize("url", ["/api/classes", "/api/classes/1"])
def test_students_cannot_read_classes(client, login, new_class, url):
    new_class()
    login(STUDENT)
    assert client.get(url).status_code == 403


# ---------- create ----------

def test_admin_creates_a_class(client, login, user_id, audit_rows):
    login(ADMIN)
    teacher = user_id(TEACHER)
    response = client.post("/api/classes",
                           json={"name": " CS200 ", "section": "A", "teacher_id": teacher})
    assert response.status_code == 201
    body = response.get_json()
    assert body["name"] == "CS200"
    assert body["section"] == "A"
    assert body["teacher_id"] == teacher
    assert body["student_count"] == 0

    row = audit_rows()[-1]
    assert row["action"] == "class.created"
    assert row["actor_id"] == user_id(ADMIN)
    assert row["target_id"] == body["id"]


@pytest.mark.parametrize("missing", ["name", "section", "teacher_id"])
def test_every_field_is_required(client, login, user_id, missing):
    login(ADMIN)
    body = {"name": "CS200", "section": "A", "teacher_id": user_id(TEACHER)}
    del body[missing]
    response = client.post("/api/classes", json=body)
    assert response.status_code == 400
    assert missing in response.get_json()["fields"]


@pytest.mark.parametrize("field,value", [("name", "   "), ("section", ""), ("name", 5),
                                         ("name", "x" * 121), ("section", "x" * 41)])
def test_blank_or_too_long_text_is_rejected(client, login, user_id, field, value):
    login(ADMIN)
    body = {"name": "CS200", "section": "A", "teacher_id": user_id(TEACHER), field: value}
    response = client.post("/api/classes", json=body)
    assert response.status_code == 400
    assert field in response.get_json()["fields"]


def test_teacher_id_must_be_a_teacher(client, login, user_id):
    login(ADMIN)
    for not_a_teacher in (user_id(STUDENT), user_id(ADMIN), 99999, "abc"):
        response = client.post("/api/classes",
                               json={"name": "CS200", "section": "A", "teacher_id": not_a_teacher})
        assert response.status_code == 400
        assert "teacher_id" in response.get_json()["fields"]


def test_teacher_id_must_be_an_active_teacher(client, login, make_user):
    inactive_teacher = make_user("teacher", active=False)
    login(ADMIN)
    response = client.post("/api/classes",
                           json={"name": "CS200", "section": "A", "teacher_id": inactive_teacher})
    assert response.status_code == 400
    assert "teacher_id" in response.get_json()["fields"]


def test_duplicate_name_and_section_is_rejected(client, login, new_class, user_id, make_user):
    new_class("CS200", "A")
    response = client.post("/api/classes",
                           json={"name": "CS200", "section": "A", "teacher_id": make_user("teacher")})
    assert response.status_code == 400
    assert "section" in response.get_json()["fields"]
    # Same name in another section is fine.
    response = client.post("/api/classes",
                           json={"name": "CS200", "section": "B", "teacher_id": user_id(TEACHER)})
    assert response.status_code == 201


def test_non_json_body_is_rejected(client, login):
    login(ADMIN)
    response = client.post("/api/classes", data="not json", content_type="application/json")
    assert response.status_code == 400


# ---------- list and view ----------

def test_teacher_sees_only_their_own_classes(client, login, new_class, make_user):
    other_teacher = make_user("teacher")
    mine = new_class("CS200", "A")
    new_class("CS300", "B", teacher_id=other_teacher)

    login(TEACHER)
    response = client.get("/api/classes")
    assert response.status_code == 200
    classes = response.get_json()
    assert [c["id"] for c in classes] == [mine]
    assert set(classes[0]) >= {"id", "name", "section", "teacher_id", "student_count"}


def test_admin_sees_every_class(client, login, new_class, make_user):
    new_class("CS200", "A")
    new_class("CS300", "B", teacher_id=make_user("teacher"))
    login(ADMIN)
    assert len(client.get("/api/classes").get_json()) == 2


def test_owner_teacher_sees_class_with_students(client, login, new_class, user_id):
    class_id = new_class()
    client.post(f"/api/classes/{class_id}/students", json={"student_id": user_id(STUDENT)})

    login(TEACHER)
    response = client.get(f"/api/classes/{class_id}")
    assert response.status_code == 200
    body = response.get_json()
    assert body["student_count"] == 1
    assert body["students"] == [
        {"id": user_id(STUDENT), "name": STUDENT["name"], "email": STUDENT["email"],
         "active": True}]
    assert b"password" not in response.data


def test_another_teacher_gets_403_on_someone_elses_class(client, login, new_class, make_user):
    class_id = new_class("CS300", "B", teacher_id=make_user("teacher"))
    login(TEACHER)
    assert client.get(f"/api/classes/{class_id}").status_code == 403


def test_admin_can_view_any_class(client, login, new_class):
    class_id = new_class()
    login(ADMIN)
    assert client.get(f"/api/classes/{class_id}").status_code == 200


@pytest.mark.parametrize("method,url,body", [
    ("get", "/api/classes/99999", None),
    ("delete", "/api/classes/99999", None),
    ("post", "/api/classes/99999/students", {"student_id": 2}),
    ("delete", "/api/classes/99999/students/2", None),
])
def test_missing_class_is_404(client, login, method, url, body):
    login(ADMIN)
    assert getattr(client, method)(url, json=body).status_code == 404


# ---------- students in a class ----------

def test_add_student_is_saved_and_audited(client, login, new_class, user_id, audit_rows):
    class_id = new_class()
    student = user_id(STUDENT)
    response = client.post(f"/api/classes/{class_id}/students", json={"student_id": student})
    assert response.status_code == 200
    assert response.get_json()["student_count"] == 1

    row = audit_rows()[-1]
    assert row["action"] == "class.student_added"
    assert row["target_id"] == class_id
    assert row["details"] == {"student_id": student}


def test_adding_the_same_student_twice_keeps_one_row(client, login, new_class, user_id,
                                                     app, audit_rows):
    class_id = new_class()
    student = user_id(STUDENT)
    for _ in range(2):
        response = client.post(f"/api/classes/{class_id}/students", json={"student_id": student})
        assert response.status_code == 200

    from app.models.school_class import SchoolClass
    with app.app_context():
        assert SchoolClass.find_by_id(class_id).student_ids() == [student]
    assert [r["action"] for r in audit_rows()].count("class.student_added") == 1


def test_only_students_can_be_added(client, login, new_class, user_id):
    class_id = new_class()
    for not_a_student in (user_id(TEACHER), user_id(ADMIN), 99999, "abc", None):
        response = client.post(f"/api/classes/{class_id}/students",
                               json={"student_id": not_a_student})
        assert response.status_code == 400
        assert "student_id" in response.get_json()["fields"]
    assert client.post(f"/api/classes/{class_id}/students", json={}).status_code == 400


def test_remove_student_is_saved_and_audited(client, login, new_class, user_id, audit_rows):
    class_id = new_class()
    student = user_id(STUDENT)
    client.post(f"/api/classes/{class_id}/students", json={"student_id": student})

    response = client.delete(f"/api/classes/{class_id}/students/{student}")
    assert response.status_code == 204
    assert client.get(f"/api/classes/{class_id}").get_json()["students"] == []

    row = audit_rows()[-1]
    assert row["action"] == "class.student_removed"
    assert row["details"] == {"student_id": student}


def test_removing_a_student_who_is_not_in_the_class_is_404(client, login, new_class, user_id):
    class_id = new_class()
    assert client.delete(f"/api/classes/{class_id}/students/{user_id(STUDENT)}").status_code == 404


# ---------- delete ----------

def test_delete_class_removes_it_and_is_audited(client, login, new_class, user_id, audit_rows):
    class_id = new_class()
    client.post(f"/api/classes/{class_id}/students", json={"student_id": user_id(STUDENT)})

    assert client.delete(f"/api/classes/{class_id}").status_code == 204
    assert client.get(f"/api/classes/{class_id}").status_code == 404

    row = audit_rows()[-1]
    assert row["action"] == "class.deleted"
    assert row["target_id"] == class_id
    assert row["details"] == {"name": "CS200", "section": "A"}


def test_every_change_writes_an_audit_row(client, login, new_class, user_id, audit_rows):
    class_id = new_class()
    student = user_id(STUDENT)
    client.post(f"/api/classes/{class_id}/students", json={"student_id": student})
    client.delete(f"/api/classes/{class_id}/students/{student}")
    client.delete(f"/api/classes/{class_id}")
    assert [r["action"] for r in audit_rows()] == [
        "class.created", "class.student_added", "class.student_removed", "class.deleted"]
    assert {r["actor_id"] for r in audit_rows()} == {user_id(ADMIN)}


def test_deleting_a_class_with_homework_is_409(
        app, client, login, new_class, user_id, audit_rows):
    class_id = new_class()
    with app.app_context():
        HomeworkAssignment.create(user_id(TEACHER), class_id, "Week 1",
                                  datetime(2026, 12, 22, 12, 0))

    login(ADMIN)
    response = client.delete(f"/api/classes/{class_id}")
    assert response.status_code == 409
    assert response.get_json()["message"] == "This class has homework assigned."
    assert client.get(f"/api/classes/{class_id}").status_code == 200
    assert "class.deleted" not in [row["action"] for row in audit_rows()]


# ---------- page ----------

def test_admin_classes_page_lists_classes_escaped(client, login, new_class):
    new_class("<b>CS200</b>", "A")
    page = client.get("/admin/classes")
    assert page.status_code == 200
    assert b"<h1>Classes</h1>" in page.data
    assert b"<b>CS200</b>" not in page.data
    assert b"&lt;b&gt;CS200&lt;/b&gt;" in page.data
    assert TEACHER["name"].encode() in page.data

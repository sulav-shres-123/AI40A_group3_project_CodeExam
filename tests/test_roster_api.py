"""US-07: an admin uploads a class roster from CSV and every student lands in the right class.

A mixed roster covers every outcome: new accounts, existing students and the four
reasons a row is skipped. The temporary password is shown once, in new_accounts.
"""
import json
from io import BytesIO

import pytest

from app.models.school_class import SchoolClass
from app.models.user import User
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


def upload(client, class_id, text, filename="roster.csv", encoding="utf-8"):
    return client.post(f"/api/classes/{class_id}/roster",
                       data={"file": (BytesIO(text.encode(encoding)), filename)},
                       content_type="multipart/form-data")


MIXED = (
    "name,email\n"
    "New One,new1@test.local\n"
    "New Two,new2@test.local\n"
    f"{STUDENT['name']},{STUDENT['email']}\n"
    "Bad Email,not-an-email\n"
    "Duplicate,new1@test.local\n"
    f"Test Teacher,{TEACHER['email']}\n"
)


# ---------- the mixed roster ----------

def test_mixed_roster_adds_links_and_skips_with_row_numbers(client, login, new_class, app):
    class_id = new_class()
    response = upload(client, class_id, MIXED)
    assert response.status_code == 200

    body = response.get_json()
    assert body["added"] == 2
    assert body["linked"] == 1
    assert body["skipped"] == 3
    assert body["errors"] == [
        {"row": 5, "email": "not-an-email", "reason": "Invalid email"},
        {"row": 6, "email": "new1@test.local", "reason": "Duplicate in file"},
        {"row": 7, "email": TEACHER["email"], "reason": "Not a student account"},
    ]
    assert sorted(account["email"] for account in body["new_accounts"]) == [
        "new1@test.local", "new2@test.local"]

    with app.app_context():
        members = SchoolClass.find_by_id(class_id).students()
    assert sorted(member["email"] for member in members) == sorted(
        [STUDENT["email"], "new1@test.local", "new2@test.local"])


def test_uploading_the_same_roster_twice_links_instead_of_duplicating(client, login,
                                                                      new_class, app):
    class_id = new_class()
    assert upload(client, class_id, MIXED).get_json()["added"] == 2

    second = upload(client, class_id, MIXED).get_json()
    assert second["added"] == 0
    assert second["linked"] == 3          # the two new students now exist, plus the original
    assert second["new_accounts"] == []

    with app.app_context():
        assert len(SchoolClass.find_by_id(class_id).students()) == 3
        emails = [user.email for user in User.list_all()]
    assert len(emails) == 5               # 3 seeded users + the 2 created; nobody added twice
    assert len(emails) == len(set(emails))


def test_created_users_are_students_with_a_temporary_password(client, login, new_class, app):
    class_id = new_class()
    body = upload(client, class_id, MIXED).get_json()
    assert len(body["new_accounts"]) == 2

    for account in body["new_accounts"]:
        with app.app_context():
            stored = User.find_by_email(account["email"])
            assert stored.role == "student"
            assert stored.must_change_password is True
            assert stored.password_hash != account["temporary_password"]
            assert stored.check_password(account["temporary_password"])

    # The temporary password signs the new student in exactly once (then they must change it).
    account = body["new_accounts"][0]
    student_client = app.test_client()
    signed_in = student_client.post("/login", data={
        "email": account["email"], "password": account["temporary_password"]})
    assert signed_in.status_code == 302
    assert student_client.get("/student/dashboard").headers["Location"].endswith(
        "/account/password")


def test_roster_upload_is_audited_without_passwords(client, login, new_class, audit_rows,
                                                    user_id):
    class_id = new_class()
    body = upload(client, class_id, MIXED).get_json()

    row = audit_rows()[-1]
    assert row["action"] == "class.roster_uploaded"
    assert row["actor_id"] == user_id(ADMIN)
    assert row["target_type"] == "class"
    assert row["target_id"] == class_id
    assert row["details"] == {"added": 2, "linked": 1, "skipped": 3}

    details = json.dumps(row["details"])
    for account in body["new_accounts"]:
        assert account["temporary_password"] not in details


# ---------- reading the file ----------

def test_excel_bom_and_messy_headers_are_accepted(client, login, new_class, app):
    class_id = new_class()
    text = "Name, Email \nBom Student,bom@test.local\n"
    response = client.post(f"/api/classes/{class_id}/roster",
                           data={"file": (BytesIO(text.encode("utf-8-sig")), "roster.csv")},
                           content_type="multipart/form-data")
    assert response.status_code == 200
    body = response.get_json()
    assert body["added"] == 1
    assert body["errors"] == []


@pytest.mark.parametrize("filename", ["roster.txt", "roster", "roster.csv.txt"])
def test_non_csv_filename_is_rejected(client, login, new_class, filename):
    class_id = new_class()
    response = upload(client, class_id, MIXED, filename=filename)
    assert response.status_code == 400
    assert response.get_json()["fields"]["file"] == "Upload a .csv file."


def test_csv_without_an_email_column_is_rejected(client, login, new_class):
    response = upload(client, new_class(), "name\nAlice\n")
    assert response.status_code == 400
    assert "file" in response.get_json()["fields"]


def test_csv_without_a_name_column_is_rejected(client, login, new_class):
    response = upload(client, new_class(), "email\nalice@test.local\n")
    assert response.status_code == 400
    assert "file" in response.get_json()["fields"]


def test_no_file_is_rejected(client, login, new_class):
    class_id = new_class()
    response = client.post(f"/api/classes/{class_id}/roster",
                           data={}, content_type="multipart/form-data")
    assert response.status_code == 400
    assert "file" in response.get_json()["fields"]


def test_non_utf8_file_is_rejected(client, login, new_class):
    class_id = new_class()
    response = client.post(f"/api/classes/{class_id}/roster",
                           data={"file": (BytesIO(b"name,email\nAndr\xe9,a@test.local\n"),
                                          "roster.csv")},
                           content_type="multipart/form-data")
    assert response.status_code == 400
    assert "file" in response.get_json()["fields"]


def test_rows_missing_a_name_or_email_are_skipped(client, login, new_class):
    class_id = new_class()
    csv_text = "name,email\nMissing Person,\n,empty@test.local\nFine,fine@test.local\n"
    body = upload(client, class_id, csv_text).get_json()
    assert body["added"] == 1
    assert body["skipped"] == 2
    assert [error["row"] for error in body["errors"]] == [2, 3]
    assert {error["reason"] for error in body["errors"]} == {"Missing name or email"}


def test_oversized_upload_is_a_json_413(client, login, new_class, app):
    class_id = new_class()
    app.config["MAX_CONTENT_LENGTH"] = 200
    try:
        response = client.post(f"/api/classes/{class_id}/roster",
                               data={"file": (BytesIO(b"name,email\n" + b"x" * 500),
                                              "roster.csv")},
                               content_type="multipart/form-data")
    finally:
        app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024
    assert response.status_code == 413
    assert response.is_json


def test_roster_over_1mb_is_still_rejected(client, login, new_class):
    class_id = new_class()
    big_csv = b"name,email\n" + b"x" * (1024 * 1024)
    response = client.post(f"/api/classes/{class_id}/roster",
                           data={"file": (BytesIO(big_csv), "roster.csv")},
                           content_type="multipart/form-data")
    assert response.status_code == 413
    assert response.is_json
    assert response.get_json()["error"] == "too_large"


# ---------- who may upload ----------

def test_teacher_cannot_upload_even_to_their_own_class(client, login, new_class):
    class_id = new_class()                # taught by TEACHER
    login(TEACHER)
    assert upload(client, class_id, MIXED).status_code == 403


def test_students_cannot_upload(client, login, new_class):
    class_id = new_class()
    login(STUDENT)
    assert upload(client, class_id, MIXED).status_code == 403


def test_visitors_are_asked_to_log_in(client, new_class):
    class_id = new_class()
    client.post("/logout")
    response = upload(client, class_id, MIXED)
    assert response.status_code == 401
    assert response.get_json()["error"] == "login_required"


def test_missing_class_is_404(client, login):
    login(ADMIN)
    assert upload(client, 99999, MIXED).status_code == 404

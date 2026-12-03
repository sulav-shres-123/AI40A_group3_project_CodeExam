"""US-07: a teacher uploads a class roster from CSV.

New students get accounts, existing students are linked to the class, and bad
or duplicate rows are skipped and listed in the summary.
"""
import io

import pytest

from app.models.school_class import SchoolClass
from app.models.user import User
from app.services.roster import CsvError, parse_roster
from tests.conftest import ADMIN, STUDENT, TEACHER

HEADER = "id,name,email,section\n"


@pytest.fixture
def teacher_class(client, login, user_id):
    """A class owned by TEACHER. Usage:  class_id = teacher_class()"""
    def create(name="CS200", section="A"):
        login(ADMIN)
        response = client.post("/api/classes", json={
            "name": name, "section": section, "teacher_id": user_id(TEACHER)})
        assert response.status_code == 201, response.get_json()
        return response.get_json()["id"]
    return create


def _upload(client, class_id, csv_text, filename="roster.csv", field="file"):
    return client.post(
        f"/api/classes/{class_id}/roster",
        data={field: (io.BytesIO(csv_text.encode("utf-8")), filename)},
        content_type="multipart/form-data",
    )


def _students_in(app, class_id):
    with app.app_context():
        return SchoolClass.find_by_id(class_id).students()


# ---------- the happy path ----------

def test_teacher_uploads_a_roster_and_new_students_get_accounts(
        client, login, app, teacher_class):
    class_id = teacher_class()
    login(TEACHER)
    csv_text = HEADER + (
        "1,Aarav Sharma,aarav@test.local,CS200-A\n"
        "2,Anisha Thapa,anisha@test.local,CS200-A\n"
        "3,Bibek Adhikari,bibek@test.local,CS200-A\n")

    response = _upload(client, class_id, csv_text)

    assert response.status_code == 200, response.get_json()
    body = response.get_json()
    assert body["added"] == 3
    assert body["linked"] == 0
    assert body["skipped"] == 0
    assert body["total"] == 3
    assert body["errors"] == []
    assert body["class"]["student_count"] == 3
    assert len(body["students"]) == 3

    with app.app_context():
        for email in ("aarav@test.local", "anisha@test.local", "bibek@test.local"):
            user = User.find_by_email(email)
            assert user is not None
            assert user.role == "student"


def test_existing_student_is_linked_not_duplicated(client, login, app, teacher_class):
    class_id = teacher_class()
    with app.app_context():
        User.create("Existing Student", "existing@test.local", "pass-123", "student")
    login(TEACHER)

    response = _upload(client, class_id,
                       HEADER + "9,Existing Student,existing@test.local,CS200-A\n")

    assert response.status_code == 200, response.get_json()
    body = response.get_json()
    assert body["added"] == 0
    assert body["linked"] == 1
    assert body["skipped"] == 0
    assert [s["email"] for s in _students_in(app, class_id)] == ["existing@test.local"]

    with app.app_context():
        rows = User.db().fetch_all(
            "SELECT id FROM users WHERE email = %s", ("existing@test.local",))
        assert len(rows) == 1        # linked, not duplicated


def test_a_student_already_in_the_class_is_skipped(client, login, teacher_class):
    class_id = teacher_class()
    login(TEACHER)
    csv_text = HEADER + "1,Some Student,some@test.local,CS200-A\n"
    assert _upload(client, class_id, csv_text).status_code == 200

    body = _upload(client, class_id, csv_text).get_json()

    assert body["added"] == 0
    assert body["linked"] == 0
    assert body["skipped"] == 1
    assert body["errors"][0]["reason"] == "Already in this class."


# ---------- skipped rows and the summary ----------

def test_invalid_and_duplicate_rows_are_skipped_and_listed(client, login, teacher_class):
    class_id = teacher_class()
    login(TEACHER)
    csv_text = HEADER + (
        "1,Good One,good@test.local,CS200-A\n"
        "2,No Email,,CS200-A\n"
        "3,Bad Email,not-an-email,CS200-A\n"
        "4,Good One Again,GOOD@test.local,CS200-A\n"      # duplicate email, different case
        "5,,missing@test.local,CS200-A\n")                 # missing name

    body = _upload(client, class_id, csv_text).get_json()

    assert body["added"] == 1
    assert body["linked"] == 0
    assert body["skipped"] == 4
    reasons = {error["row"]: error["reason"] for error in body["errors"]}
    assert reasons[3] == "Missing email."
    assert reasons[4] == "Invalid email address."
    assert "Duplicate of row 2" in reasons[5]
    assert reasons[6] == "Missing name."


def test_a_staff_email_is_skipped(client, login, teacher_class):
    class_id = teacher_class()
    login(TEACHER)
    csv_text = HEADER + f"1,{TEACHER['name']},{TEACHER['email']},CS200-A\n"

    body = _upload(client, class_id, csv_text).get_json()

    assert body["added"] == 0
    assert body["linked"] == 0
    assert body["skipped"] == 1
    assert body["errors"][0]["reason"] == "This email belongs to a staff account."


def test_emails_are_normalised(client, login, app, teacher_class):
    class_id = teacher_class()
    login(TEACHER)
    csv_text = HEADER + "1,Mixed Case,  Mixed.Case@Test.Local  ,CS200-A\n"

    body = _upload(client, class_id, csv_text).get_json()

    assert body["added"] == 1
    with app.app_context():
        assert User.find_by_email("mixed.case@test.local") is not None


# ---------- whole-file validation ----------

def test_a_missing_name_or_email_column_rejects_the_file(client, login, teacher_class):
    class_id = teacher_class()
    login(TEACHER)

    response = _upload(client, class_id, "id,full_name,mail\n1,A,a@test.local\n")

    assert response.status_code == 400
    assert "name" in response.get_json()["message"]
    assert "email" in response.get_json()["message"]


def test_a_non_csv_file_is_rejected(client, login, teacher_class):
    class_id = teacher_class()
    login(TEACHER)

    response = _upload(client, class_id, HEADER + "1,A,a@test.local,A\n",
                       filename="roster.txt")

    assert response.status_code == 400
    assert response.get_json()["message"] == "Only .csv files are accepted."


def test_a_missing_file_is_rejected(client, login, teacher_class):
    class_id = teacher_class()
    login(TEACHER)

    response = client.post(f"/api/classes/{class_id}/roster",
                           data={}, content_type="multipart/form-data")

    assert response.status_code == 400
    assert response.get_json()["message"] == "Choose a CSV file to upload."


# ---------- who may upload ----------

def test_students_cannot_upload_a_roster(client, login, teacher_class):
    class_id = teacher_class()
    login(STUDENT)
    response = _upload(client, class_id, HEADER + "1,A,a@test.local,A\n")
    assert response.status_code == 403


def test_visitors_cannot_upload_a_roster(client, teacher_class):
    class_id = teacher_class()
    client.post("/logout")          # teacher_class() left the admin logged in
    response = _upload(client, class_id, HEADER + "1,A,a@test.local,A\n")
    assert response.status_code == 401
    assert response.get_json()["error"] == "login_required"


def test_another_teacher_cannot_upload_to_someone_elses_class(
        client, login, app, teacher_class):
    class_id = teacher_class()
    with app.app_context():
        User.create("Other Teacher", "other@test.local", "pass-123", "teacher")
    login({"name": "Other Teacher", "email": "other@test.local", "password": "pass-123"})

    response = _upload(client, class_id, HEADER + "1,A,a@test.local,A\n")

    assert response.status_code == 403


def test_admin_can_upload_to_any_class(client, login, teacher_class):
    class_id = teacher_class()
    login(ADMIN)

    response = _upload(client, class_id, HEADER + "1,Admin Added,adminadded@test.local,A\n")

    assert response.status_code == 200, response.get_json()
    assert response.get_json()["added"] == 1


# ---------- audit ----------

def test_upload_writes_one_audit_row(client, login, teacher_class, audit_rows):
    class_id = teacher_class()
    login(TEACHER)
    _upload(client, class_id, HEADER + "1,A,a@test.local,A\n")

    rows = [row for row in audit_rows() if row["action"] == "class.roster_imported"]
    assert len(rows) == 1
    assert rows[0]["details"] == {"added": 1, "linked": 0, "skipped": 0}


# ---------- the parser on its own ----------

def test_parser_accepts_a_bom_and_extra_columns():
    rows, skipped = parse_roster("\ufeffname,email,anything\nA,a@test.local,x\n")
    assert rows == [{"row": 2, "name": "A", "email": "a@test.local"}]
    assert skipped == []


def test_parser_strips_whitespace_and_lowercases_email():
    rows, _ = parse_roster("Name,Email\n  A B  ,  A@B.COM \n")
    assert rows[0]["name"] == "A B"
    assert rows[0]["email"] == "a@b.com"


def test_parser_rejects_a_file_without_headers():
    with pytest.raises(CsvError):
        parse_roster("")

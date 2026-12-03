"""Foundation for US-03, US-08, US-12 and US-13: exam_classes, exam_sessions, the server
clock and the shared student access check."""
from datetime import datetime, timedelta, timezone

import pymysql
import pytest
from werkzeug.exceptions import HTTPException

from app.database import get_db
from app.models.exam import Exam
from app.models.school_class import SchoolClass
from app.services import clock
from app.services.exam_access import check_student_access
from tests.conftest import ADMIN, STUDENT, TEACHER

OPENS = datetime(2026, 12, 10, 9, 0)
CLOSES = datetime(2026, 12, 10, 11, 0)


# ---------- helpers: build data straight in the database ----------

@pytest.fixture
def world(app, user_id, make_user):
    """A published exam assigned to class A (which has STUDENT in it), plus class B
    (unassigned) with another student in it. Returns the ids."""
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    outsider = make_user("student")
    with app.app_context():
        exam = Exam.create(teacher, "Midterm", 90, opens_at=OPENS, closes_at=CLOSES,
                           status="published")
        class_a = SchoolClass.create("CS200", "A", teacher)
        class_b = SchoolClass.create("CS200", "B", teacher)
        class_a.add_student(student)
        class_b.add_student(outsider)
        assign(exam.id, class_a.id)
    return {"exam": exam.id, "class_a": class_a.id, "class_b": class_b.id,
            "student": student, "outsider": outsider, "teacher": teacher}


def assign(exam_id, class_id):
    db = get_db()
    with db.transaction():
        db.execute("INSERT INTO exam_classes (exam_id, class_id) VALUES (%s, %s)",
                   (exam_id, class_id))


def start_session(exam_id, student_id, started_at=OPENS):
    db = get_db()
    with db.transaction():
        return db.execute(
            "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at)"
            " VALUES (%s, %s, %s, %s)",
            (exam_id, student_id, started_at, started_at + timedelta(minutes=90)))


def set_status(exam_id, status):
    db = get_db()
    with db.transaction():
        db.execute("UPDATE exams SET status = %s WHERE id = %s", (status, exam_id))


def refusal(app, exam_id, student_id, path="/api/exams/1/start", **kwargs):
    """Run check_student_access inside a fake request. Returns the HTTP error, or None.
    Read its status with status_of(): a JSON refusal carries it on the response."""
    with app.test_request_context(path):
        try:
            check_student_access(Exam.find_by_id(exam_id), student_id, **kwargs)
        except HTTPException as refused:
            return refused
    return None


def status_of(refused):
    return refused.get_response().status_code


# ---------- clock ----------

def test_clock_now_is_naive_utc():
    now = clock.now()
    assert now.tzinfo is None
    assert abs(now - datetime.now(timezone.utc).replace(tzinfo=None)) < timedelta(seconds=5)


# ---------- exam_sessions ----------

def test_one_session_per_student_per_exam(app, world):
    with app.app_context():
        start_session(world["exam"], world["student"])
        with pytest.raises(pymysql.err.IntegrityError):
            start_session(world["exam"], world["student"])


def test_session_defaults(app, world):
    with app.app_context():
        session_id = start_session(world["exam"], world["student"])
        row = get_db().fetch_one("SELECT * FROM exam_sessions WHERE id = %s", (session_id,))
    assert row["status"] == "active"
    assert float(row["time_multiplier"]) == 1.0
    assert row["extra_minutes"] == 0
    assert row["submitted_at"] is None


def test_session_status_must_be_known(app, world):
    with app.app_context():
        session_id = start_session(world["exam"], world["student"])
        db = get_db()
        with pytest.raises(pymysql.err.OperationalError):   # CHECK constraint (MySQL 3819)
            with db.transaction():
                db.execute("UPDATE exam_sessions SET status = 'paused' WHERE id = %s",
                           (session_id,))


def test_has_started(app, world):
    with app.app_context():
        exam = Exam.find_by_id(world["exam"])
        assert exam.has_started() is False
        start_session(world["exam"], world["student"])
        assert exam.has_started() is True


def test_exam_with_a_session_cannot_be_deleted_in_the_database(app, world):
    with app.app_context():
        start_session(world["exam"], world["student"])
        db = get_db()
        with pytest.raises(pymysql.err.IntegrityError):
            with db.transaction():
                db.execute("DELETE FROM exams WHERE id = %s", (world["exam"],))


# ---------- Exam helpers ----------

def test_class_ids_and_is_assigned_to_student(app, world):
    with app.app_context():
        exam = Exam.find_by_id(world["exam"])
        assert exam.class_ids() == [world["class_a"]]
        assert exam.is_assigned_to_student(world["student"]) is True
        assert exam.is_assigned_to_student(world["outsider"]) is False
        assign(world["exam"], world["class_b"])
        assert exam.class_ids() == [world["class_a"], world["class_b"]]
        assert exam.is_assigned_to_student(world["outsider"]) is True


# ---------- check_student_access ----------

def test_student_in_an_assigned_class_of_a_published_exam_is_allowed(app, world):
    assert refusal(app, world["exam"], world["student"]) is None


def test_student_outside_the_assigned_classes_gets_403(app, world):
    refused = refusal(app, world["exam"], world["outsider"])
    assert status_of(refused) == 403


@pytest.mark.parametrize("status", ["draft", "closed", "archived"])
def test_unpublished_exam_is_404_for_students(app, world, status):
    with app.app_context():
        set_status(world["exam"], status)
    assert status_of(refusal(app, world["exam"], world["student"])) == 404


def test_missing_exam_is_404(app, world):
    assert status_of(refusal(app, 99999, world["student"])) == 404


def test_before_opens_at_with_need_open_is_403(app, world, monkeypatch):
    monkeypatch.setattr("app.services.clock.now", lambda: OPENS - timedelta(minutes=1))
    refused = refusal(app, world["exam"], world["student"], need_open=True)
    assert status_of(refused) == 403
    assert refused.response.get_json()["message"] == "This exam hasn't opened yet"


def test_at_or_after_opens_at_with_need_open_is_allowed(app, world, monkeypatch):
    for moment in (OPENS, OPENS + timedelta(minutes=30)):
        monkeypatch.setattr("app.services.clock.now", lambda moment=moment: moment)
        assert refusal(app, world["exam"], world["student"], need_open=True) is None


def test_without_need_open_the_open_time_is_not_checked(app, world, monkeypatch):
    monkeypatch.setattr("app.services.clock.now", lambda: OPENS - timedelta(days=1))
    assert refusal(app, world["exam"], world["student"]) is None


def test_exam_with_no_opens_at_counts_as_open(app, world, monkeypatch):
    with app.app_context():
        db = get_db()
        with db.transaction():
            db.execute("UPDATE exams SET opens_at = NULL WHERE id = %s", (world["exam"],))
    monkeypatch.setattr("app.services.clock.now", lambda: OPENS - timedelta(days=1))
    assert refusal(app, world["exam"], world["student"], need_open=True) is None


def test_api_refusals_are_json_and_page_refusals_are_html(app, world):
    api = refusal(app, world["exam"], world["outsider"], path="/api/exams/1")
    assert api.response.is_json
    assert api.response.get_json()["message"]

    page = refusal(app, world["exam"], world["outsider"], path="/student/exams/1")
    assert status_of(page) == 403
    assert page.response is None        # Flask renders the normal 403 page


# ---------- deleting a class (US-29 TODO) ----------

def test_deleting_a_class_with_an_exam_assigned_is_409(client, login, world, audit_rows):
    login(ADMIN)
    response = client.delete(f"/api/classes/{world['class_a']}")
    assert response.status_code == 409
    assert response.get_json()["message"] == "This class has exams assigned."
    assert client.get(f"/api/classes/{world['class_a']}").status_code == 200   # still there
    assert "class.deleted" not in [r["action"] for r in audit_rows()]


def test_deleting_a_class_with_no_exams_still_works(client, login, world):
    login(ADMIN)
    assert client.delete(f"/api/classes/{world['class_b']}").status_code == 204


def test_delete_race_is_caught_as_409(client, login, world, monkeypatch):
    """If an exam is assigned between the check and the delete, the RESTRICT key refuses
    the delete and the API still answers 409 rather than 500."""
    monkeypatch.setattr(SchoolClass, "has_exams", lambda self: False)
    login(ADMIN)
    assert client.delete(f"/api/classes/{world['class_a']}").status_code == 409

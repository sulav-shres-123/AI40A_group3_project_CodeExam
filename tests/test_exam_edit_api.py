"""US-03: a teacher can view, edit, archive and delete their own exam."""
from datetime import datetime, timedelta

from app.database import get_db
from app.models.user import User
from tests.conftest import STUDENT, TEACHER

EXAM = {
    "title": "Midterm Programming Exam",
    "duration_minutes": 90,
    "opens_at": "2026-12-10T09:00:00",
    "closes_at": "2026-12-10T11:00:00",
}


def _create_exam(client, **overrides):
    response = client.post("/api/exams", json={**EXAM, **overrides})
    assert response.status_code == 201
    return response.get_json()


def _add_question(client, exam_id, title="Reverse a string"):
    response = client.post(f"/api/exams/{exam_id}/questions",
                           json={"title": title, "statement": "Return the input reversed."})
    assert response.status_code == 201
    return response.get_json()


def _start_session(app, exam_id, student_id):
    """Insert a session straight into the database, the way US-12's start route would."""
    started = datetime(2026, 12, 10, 9, 5)
    with app.app_context():
        db = get_db()
        with db.transaction():
            db.execute(
                "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at)"
                " VALUES (%s, %s, %s, %s)",
                (exam_id, student_id, started, started + timedelta(minutes=90)))


def _other_teacher(app):
    with app.app_context():
        return User.create("Other Teacher", "other-editor@test.local", "other-pass-1", "teacher")


def _login_as_other_teacher(client, app, login):
    other = _other_teacher(app)
    login({"name": other.name, "email": other.email, "password": "other-pass-1"})


# ---------- GET /api/exams/<id> ----------

def test_teacher_sees_the_exam_and_its_questions_in_position_order(client, login):
    login(TEACHER)
    exam = _create_exam(client)
    first = _add_question(client, exam["id"], "First")
    second = _add_question(client, exam["id"], "Second")

    response = client.get(f"/api/exams/{exam['id']}")

    assert response.status_code == 200
    body = response.get_json()
    assert body["id"] == exam["id"]
    assert body["title"] == EXAM["title"]
    assert [question["id"] for question in body["questions"]] == [first["id"], second["id"]]
    assert [question["position"] for question in body["questions"]] == [1, 2]
    assert body["can_delete"] is True
    assert body["locked_fields"] == []


def test_view_locks_the_window_once_a_student_has_started(client, app, login, user_id):
    login(TEACHER)
    exam = _create_exam(client)
    _start_session(app, exam["id"], user_id(STUDENT))

    body = client.get(f"/api/exams/{exam['id']}").get_json()

    assert body["can_delete"] is False
    assert body["locked_fields"] == ["duration_minutes", "opens_at", "closes_at"]


def test_another_teacher_cannot_view_someone_elses_exam(client, app, login):
    login(TEACHER)
    exam = _create_exam(client)
    _login_as_other_teacher(client, app, login)

    assert client.get(f"/api/exams/{exam['id']}").status_code == 403


def test_students_cannot_view_an_exam_this_way(client, login):
    login(TEACHER)
    exam = _create_exam(client)
    login(STUDENT)

    assert client.get(f"/api/exams/{exam['id']}").status_code == 403


def test_viewing_a_missing_exam_is_404(client, login):
    login(TEACHER)
    assert client.get("/api/exams/999999").status_code == 404


def test_visitors_cannot_view_exams(client):
    exam_id = 1
    response = client.get(f"/api/exams/{exam_id}")
    assert response.status_code == 401
    assert response.get_json()["error"] == "login_required"
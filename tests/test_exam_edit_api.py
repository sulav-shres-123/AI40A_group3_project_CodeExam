"""US-03: a teacher can view, edit, archive and delete their own exam."""
from datetime import datetime, timedelta

import pytest

from app.database import get_db
from app.models.exam import Exam
from app.models.question import Question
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


def _add_test_case(client, question_id, **overrides):
    response = client.post(f"/api/questions/{question_id}/tests",
                           json={"stdin": "abc", "expected_stdout": "cba",
                                 "is_hidden": True, "weight": 1, **overrides})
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


# ---------- PATCH /api/exams/<id> ----------

def test_teacher_can_edit_the_title_and_duration_before_anyone_starts(client, login):
    login(TEACHER)
    exam = _create_exam(client)

    response = client.patch(f"/api/exams/{exam['id']}",
                            json={"title": "Corrected Midterm", "duration_minutes": 120})

    assert response.status_code == 200
    body = response.get_json()
    assert body["title"] == "Corrected Midterm"
    assert body["duration_minutes"] == 120
    saved = client.get(f"/api/exams/{exam['id']}").get_json()
    assert saved["title"] == "Corrected Midterm"
    assert saved["duration_minutes"] == 120


def test_teacher_can_move_the_window_before_anyone_starts(client, login):
    login(TEACHER)
    exam = _create_exam(client)

    response = client.patch(f"/api/exams/{exam['id']}",
                            json={"opens_at": "2026-12-11T09:00:00",
                                  "closes_at": "2026-12-11T10:30:00"})

    assert response.status_code == 200
    body = response.get_json()
    assert body["opens_at"] == "2026-12-11T09:00:00"
    assert body["closes_at"] == "2026-12-11T10:30:00"


def test_after_a_session_only_the_title_can_change(client, app, login, user_id):
    login(TEACHER)
    exam = _create_exam(client)
    _start_session(app, exam["id"], user_id(STUDENT))

    duration = client.patch(f"/api/exams/{exam['id']}", json={"duration_minutes": 30})
    assert duration.status_code == 409
    assert "duration_minutes" in duration.get_json()["fields"]

    title = client.patch(f"/api/exams/{exam['id']}", json={"title": "Still editable"})
    assert title.status_code == 200
    assert title.get_json()["title"] == "Still editable"


@pytest.mark.parametrize("field,value", [
    ("opens_at", "2026-12-10T08:00:00"),
    ("closes_at", "2026-12-10T12:00:00"),
])
def test_after_a_session_the_window_is_locked(client, app, login, user_id, field, value):
    login(TEACHER)
    exam = _create_exam(client)
    _start_session(app, exam["id"], user_id(STUDENT))

    response = client.patch(f"/api/exams/{exam['id']}", json={field: value})

    assert response.status_code == 409
    assert field in response.get_json()["fields"]


def test_patch_enforces_close_after_open_against_the_stored_window(client, login):
    login(TEACHER)
    exam = _create_exam(client)          # opens 09:00, closes 11:00

    closes_too_early = client.patch(f"/api/exams/{exam['id']}",
                                    json={"closes_at": "2026-12-10T08:00:00"})
    assert closes_too_early.status_code == 400
    assert "closes_at" in closes_too_early.get_json()["fields"]

    opens_too_late = client.patch(f"/api/exams/{exam['id']}",
                                  json={"opens_at": "2026-12-10T12:00:00"})
    assert opens_too_late.status_code == 400
    assert "closes_at" in opens_too_late.get_json()["fields"]


@pytest.mark.parametrize("body,field", [
    ({"title": "   "}, "title"),
    ({"duration_minutes": 0}, "duration_minutes"),
    ({"duration_minutes": 1.5}, "duration_minutes"),
    ({"opens_at": "not-a-date"}, "opens_at"),
])
def test_patch_uses_the_create_validation(client, login, body, field):
    login(TEACHER)
    exam = _create_exam(client)

    response = client.patch(f"/api/exams/{exam['id']}", json=body)

    assert response.status_code == 400
    assert field in response.get_json()["fields"]


def test_empty_patch_is_400(client, login):
    login(TEACHER)
    exam = _create_exam(client)
    assert client.patch(f"/api/exams/{exam['id']}", json={}).status_code == 400


def test_patch_cannot_change_status(client, login):
    login(TEACHER)
    exam = _create_exam(client)

    response = client.patch(f"/api/exams/{exam['id']}", json={"status": "published"})

    assert response.status_code == 400
    assert client.get(f"/api/exams/{exam['id']}").get_json()["status"] == "draft"


def test_another_teacher_cannot_edit(client, app, login):
    login(TEACHER)
    exam = _create_exam(client)
    _login_as_other_teacher(client, app, login)

    assert client.patch(f"/api/exams/{exam['id']}",
                        json={"title": "Not mine"}).status_code == 403


def test_students_cannot_edit(client, login):
    login(TEACHER)
    exam = _create_exam(client)
    login(STUDENT)

    assert client.patch(f"/api/exams/{exam['id']}", json={"title": "Hacked"}).status_code == 403


def test_editing_a_missing_exam_is_404(client, login):
    login(TEACHER)
    assert client.patch("/api/exams/999999", json={"title": "Ghost"}).status_code == 404


def test_visitors_cannot_edit(client):
    response = client.patch("/api/exams/1", json={"title": "Ghost"})
    assert response.status_code == 401
    assert response.get_json()["error"] == "login_required"


# ---------- DELETE /api/exams/<id> ----------

def test_deleting_an_exam_removes_its_questions_and_tests(client, app, login):
    login(TEACHER)
    exam = _create_exam(client)
    question = _add_question(client, exam["id"])
    test = _add_test_case(client, question["id"])

    assert client.delete(f"/api/exams/{exam['id']}").status_code == 204

    with app.app_context():
        assert Question.find_by_id(question["id"]) is None
        assert get_db().fetch_one("SELECT 1 FROM test_cases WHERE id = %s",
                                  (test["id"],)) is None
    assert client.get(f"/api/exams/{exam['id']}").status_code == 404


def test_an_exam_with_a_session_cannot_be_deleted(client, app, login, user_id):
    login(TEACHER)
    exam = _create_exam(client)
    _add_question(client, exam["id"])
    _start_session(app, exam["id"], user_id(STUDENT))

    response = client.delete(f"/api/exams/{exam['id']}")

    assert response.status_code == 409
    assert response.get_json()["message"] == \
        "Students have started this exam. Archive it instead."
    body = client.get(f"/api/exams/{exam['id']}").get_json()
    assert len(body["questions"]) == 1


def test_delete_race_is_caught_as_409(client, app, login, user_id, monkeypatch):
    """If a session appears between the check and the delete, exam_sessions RESTRICT
    refuses the delete and the API still answers 409 rather than 500."""
    login(TEACHER)
    exam = _create_exam(client)
    _start_session(app, exam["id"], user_id(STUDENT))
    monkeypatch.setattr(Exam, "has_started", lambda self: False)

    assert client.delete(f"/api/exams/{exam['id']}").status_code == 409


# ---------- archive and unarchive ----------

def test_teacher_can_archive_an_exam(client, login):
    login(TEACHER)
    exam = _create_exam(client)

    response = client.post(f"/api/exams/{exam['id']}/archive")

    assert response.status_code == 200
    assert response.get_json()["status"] == "archived"


def test_archive_is_allowed_after_students_start(client, app, login, user_id):
    login(TEACHER)
    exam = _create_exam(client)
    _start_session(app, exam["id"], user_id(STUDENT))

    response = client.post(f"/api/exams/{exam['id']}/archive")

    assert response.status_code == 200
    assert response.get_json()["status"] == "archived"


def test_unarchive_before_any_session_returns_to_draft(client, login):
    login(TEACHER)
    exam = _create_exam(client)
    client.post(f"/api/exams/{exam['id']}/archive")

    response = client.post(f"/api/exams/{exam['id']}/unarchive")

    assert response.status_code == 200
    assert response.get_json()["status"] == "draft"


def test_unarchive_after_a_session_returns_to_closed(client, app, login, user_id):
    login(TEACHER)
    exam = _create_exam(client)
    _start_session(app, exam["id"], user_id(STUDENT))
    client.post(f"/api/exams/{exam['id']}/archive")

    response = client.post(f"/api/exams/{exam['id']}/unarchive")

    assert response.status_code == 200
    assert response.get_json()["status"] == "closed"


def test_unarchive_inside_the_window_publishes_again(client, app, login, user_id, monkeypatch):
    # An archive by mistake during the exam must not end it for students yet to start.
    monkeypatch.setattr("app.services.clock.now", lambda: datetime(2026, 12, 10, 10, 0))
    login(TEACHER)
    exam = _create_exam(client)
    _start_session(app, exam["id"], user_id(STUDENT))
    client.post(f"/api/exams/{exam['id']}/archive")

    response = client.post(f"/api/exams/{exam['id']}/unarchive")

    assert response.status_code == 200
    assert response.get_json()["status"] == "published"


def test_archive_and_unarchive_are_audited(client, app, login):
    login(TEACHER)
    exam = _create_exam(client)
    client.post(f"/api/exams/{exam['id']}/archive")
    client.post(f"/api/exams/{exam['id']}/unarchive")
    with app.app_context():
        actions = [row["action"] for row in get_db().fetch_all(
            "SELECT action FROM audit_log WHERE target_type = 'exam' AND target_id = %s"
            " ORDER BY id", (exam["id"],))]
    assert actions == ["exam.archived", "exam.unarchived"]


def test_unarchive_needs_an_archived_exam(client, login):
    login(TEACHER)
    exam = _create_exam(client)
    assert client.post(f"/api/exams/{exam['id']}/unarchive").status_code == 409


# ---------- refusals on the lifecycle endpoints ----------

def test_another_teacher_cannot_delete_or_archive(client, app, login):
    login(TEACHER)
    exam = _create_exam(client)
    _login_as_other_teacher(client, app, login)

    assert client.delete(f"/api/exams/{exam['id']}").status_code == 403
    assert client.post(f"/api/exams/{exam['id']}/archive").status_code == 403
    assert client.post(f"/api/exams/{exam['id']}/unarchive").status_code == 403


def test_students_cannot_delete_or_archive(client, login):
    login(TEACHER)
    exam = _create_exam(client)
    login(STUDENT)

    assert client.delete(f"/api/exams/{exam['id']}").status_code == 403
    assert client.post(f"/api/exams/{exam['id']}/archive").status_code == 403
    assert client.post(f"/api/exams/{exam['id']}/unarchive").status_code == 403


@pytest.mark.parametrize("method,path", [
    ("delete", "/api/exams/999999"),
    ("post", "/api/exams/999999/archive"),
    ("post", "/api/exams/999999/unarchive"),
])
def test_lifecycle_on_a_missing_exam_is_404(client, login, method, path):
    login(TEACHER)
    assert getattr(client, method)(path).status_code == 404


def test_visitors_cannot_touch_the_lifecycle(client):
    assert client.delete("/api/exams/1").status_code == 401
    assert client.post("/api/exams/1/archive").status_code == 401
    assert client.post("/api/exams/1/unarchive").status_code == 401
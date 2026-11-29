"""US-02: a teacher can create an exam; it starts as a draft."""
import pytest

from tests.conftest import STUDENT, TEACHER

VALID = {
    "title": "Midterm Programming Exam",
    "duration_minutes": 90,
    "language": "python",
    "opens_at": "2026-12-10T09:00:00",
    "closes_at": "2026-12-10T11:00:00",
}


def test_teacher_can_create_a_draft_exam(client, login):
    login(TEACHER)
    response = client.post("/api/exams", json=VALID)
    assert response.status_code == 201
    exam = response.get_json()
    assert exam["title"] == VALID["title"]
    assert exam["duration_minutes"] == 90
    assert exam["language"] == "python"
    assert exam["status"] == "draft"
    assert exam["teacher_id"]
    assert exam["id"]


def test_new_exam_is_always_a_draft(client, login):
    login(TEACHER)
    response = client.post("/api/exams", json={**VALID, "status": "published"})
    assert response.status_code == 201
    assert response.get_json()["status"] == "draft"


@pytest.mark.parametrize("body", [
    {},
    {"title": "", "duration_minutes": 60},
    {"title": "   ", "duration_minutes": 60},
    {"duration_minutes": 60},
])
def test_title_is_required(client, login, body):
    login(TEACHER)
    response = client.post("/api/exams", json=body)
    assert response.status_code == 400
    assert response.is_json
    assert "title" in response.get_json()["fields"]


@pytest.mark.parametrize("duration", [0, -10, "ninety", None, 1.5])
def test_duration_must_be_a_positive_whole_number(client, login, duration):
    login(TEACHER)
    response = client.post("/api/exams", json={**VALID, "duration_minutes": duration})
    assert response.status_code == 400
    assert "duration_minutes" in response.get_json()["fields"]


def test_close_must_be_after_open(client, login):
    login(TEACHER)
    body = {**VALID, "closes_at": VALID["opens_at"]}
    response = client.post("/api/exams", json=body)
    assert response.status_code == 400
    assert "closes_at" in response.get_json()["fields"]


@pytest.mark.parametrize("field,value", [
    ("opens_at", "not-a-date"),
    ("closes_at", 12345),
])
def test_dates_must_be_iso_strings(client, login, field, value):
    login(TEACHER)
    response = client.post("/api/exams", json={**VALID, field: value})
    assert response.status_code == 400
    assert field in response.get_json()["fields"]


def test_open_and_close_window_is_optional(client, login):
    login(TEACHER)
    body = {"title": "Unscheduled draft", "duration_minutes": 30}
    response = client.post("/api/exams", json=body)
    assert response.status_code == 201
    exam = response.get_json()
    assert exam["opens_at"] is None
    assert exam["closes_at"] is None


def test_students_cannot_create_exams(client, login):
    login(STUDENT)
    response = client.post("/api/exams", json=VALID)
    assert response.status_code == 403


def test_anonymous_cannot_create_exams(client):
    response = client.post("/api/exams", json=VALID)
    assert response.status_code == 401
    assert response.get_json()["error"] == "login_required"


def test_non_json_body_is_rejected(client, login):
    login(TEACHER)
    response = client.post("/api/exams", data="not json", content_type="application/json")
    assert response.status_code == 400
    assert response.is_json

"""The teacher's exam list says which exams have started, so the page can hide the
Unpublish and Delete buttons that the server would refuse with 409 anyway."""
from datetime import datetime

from tests.conftest import STUDENT, TEACHER
from tests.test_exam_instructions import _published_exam, _set_now


def test_exam_list_marks_started_exams(app, client, login, user_id, monkeypatch):
    exam_id = _published_exam(app, user_id)
    login(TEACHER)
    listed = {item["id"]: item for item in client.get("/api/exams").get_json()}
    assert listed[exam_id]["has_started"] is False

    _set_now(monkeypatch, datetime(2026, 12, 10, 9, 30))
    login(STUDENT)
    assert client.post(f"/api/exams/{exam_id}/start").status_code in (200, 201)

    login(TEACHER)
    listed = {item["id"]: item for item in client.get("/api/exams").get_json()}
    assert listed[exam_id]["has_started"] is True
    assert client.post(f"/api/exams/{exam_id}/unpublish").status_code == 409
    assert client.delete(f"/api/exams/{exam_id}").status_code == 409


def test_dashboard_script_hides_unpublish_and_delete_once_started(client):
    script = client.get("/static/js/teacher_dashboard.js").get_data(as_text=True)
    assert 'e.status === "published" && !e.has_started' in script
    assert '${e.has_started\n            ? "" : `<button type="button" class="btn small danger" data-act="del">Delete</button>`}' in script.replace("\r\n", "\n")

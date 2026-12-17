"""The frontend pages are wired into Flask: right page per role, role checks, static files."""
import pytest

from tests.conftest import ADMIN, STUDENT, TEACHER


def test_login_form_posts_real_fields(client):
    page = client.get("/login").data
    assert b'method="post"' in page
    assert b'name="email"' in page
    assert b'name="password"' in page
    assert b'name="csrf_token"' in page


def test_teacher_lands_on_teacher_dashboard(client, login):
    login(TEACHER)
    response = client.get("/")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/teacher/dashboard")
    page = client.get("/teacher/dashboard")
    assert page.status_code == 200
    assert b"Instructor Portal" in page.data


def test_student_lands_on_the_student_dashboard(client, login):
    login(STUDENT)
    response = client.get("/")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/student/dashboard")
    page = client.get("/student/dashboard")
    assert page.status_code == 200
    assert b"Overview" in page.data


def test_student_dashboard_has_the_available_exams_section(client, login):
    login(STUDENT)
    page = client.get("/student/dashboard").data
    assert b"Your exams" in page
    assert b'id="examRows"' in page
    assert b"/api/student/exams" in client.get(
        "/static/js/student_dashboard.js").data


def test_student_exams_page_opens_for_a_student(client, login):
    """US-12: the My exams page renders and loads its data from the API."""
    login(STUDENT)
    page = client.get("/student/exams")
    assert page.status_code == 200
    assert b"My exams" in page.data
    assert b"student_exams.js" in page.data
    js = client.get("/static/js/student_exams.js").data
    assert b"/api/student/exams" in js


def test_teacher_cannot_open_the_student_exams_page(client, login):
    login(TEACHER)
    assert client.get("/student/exams").status_code == 403


def test_student_exams_page_needs_login(client):
    response = client.get("/student/exams")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_student_cannot_open_teacher_dashboard(client, login):
    login(STUDENT)
    assert client.get("/teacher/dashboard").status_code == 403


def test_teacher_cannot_open_student_dashboard(client, login):
    login(TEACHER)
    assert client.get("/student/dashboard").status_code == 403


@pytest.mark.parametrize("url", ["/teacher/dashboard", "/student/dashboard"])
def test_dashboards_need_login(client, url):
    response = client.get(url)
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_student_overview_api(client, login):
    login(STUDENT)
    data = client.get("/api/student/overview").get_json()
    assert data["student"]["name"] == STUDENT["name"]
    assert data["courses"] == []


def test_teacher_dashboard_js_loads_exams_from_server(client):
    js = client.get("/static/js/teacher_dashboard.js").data
    assert b"codeexam_exams" not in js


def test_teacher_dashboard_classes_come_from_the_server(client, login):
    """US-08: the exam form lists the teacher's real classes, not a hard-coded CS200-A/B."""
    login(TEACHER)
    page = client.get("/teacher/dashboard").get_data(as_text=True)
    assert "CS200-A" not in page
    assert 'id="classList"' in page
    js = client.get("/static/js/teacher_dashboard.js").get_data(as_text=True)
    assert "CS200-A" not in js
    assert "/api/classes" in js


def test_teacher_dashboard_saves_classes_and_close_time(client, login):
    """US-08: the exam form has its own close time and saves the ticked classes."""
    login(TEACHER)
    page = client.get("/teacher/dashboard").get_data(as_text=True)
    assert 'id="closes"' in page
    js = client.get("/static/js/teacher_dashboard.js").get_data(as_text=True)
    assert "/classes`" in js                 # PUT /api/exams/<id>/classes
    assert 'method: "PUT"' in js
    assert "class_ids" in js
    assert "form.closes.value" in js         # closes_at comes from the field


def test_teacher_dashboard_publishes_through_the_publish_check(client, login):
    """US-08: "Schedule exam" asks the server what blocks publishing, then publishes."""
    login(TEACHER)
    page = client.get("/teacher/dashboard").get_data(as_text=True)
    assert 'id="publishProblems"' in page
    js = client.get("/static/js/teacher_dashboard.js").get_data(as_text=True)
    assert "/publish-check`" in js
    assert "/publish`" in js
    assert "/unpublish`" in js
    assert 'data-act="unpublish"' in js


def test_student_overview_api_needs_login(client):
    response = client.get("/api/student/overview")
    assert response.status_code == 401
    assert response.get_json()["error"] == "login_required"


def test_admin_roster_page_renders_upload_form(client, login):
    login(ADMIN)
    page = client.get("/admin/roster")
    assert page.status_code == 200
    assert b"Upload class roster" in page.data
    assert b"roster.css" in page.data
    assert b"admin_roster.js" in page.data


def test_roster_page_is_admin_only(client, login):
    login(TEACHER)
    assert client.get("/admin/roster").status_code == 403


def test_roster_page_needs_login(client):
    response = client.get("/admin/roster")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


@pytest.mark.parametrize("path", [
    "/static/css/app.css",
    "/static/css/login.css",
    "/static/css/landing.css",
    "/static/css/teacher_dashboard.css",
    "/static/css/student_dashboard.css",
    "/static/css/student_exams.css",
    "/static/css/practice_bank.css",
    "/static/css/practice_attempt.css",
    "/static/css/practice_history.css",
    "/static/css/teacher_practice.css",
    "/static/css/exam_instructions.css",
    "/static/css/roster.css",
    "/static/js/login.js",
    "/static/js/landing.js",
    "/static/js/teacher_dashboard.js",
    "/static/js/student_dashboard.js",
    "/static/js/student_exams.js",
    "/static/js/practice_bank.js",
    "/static/js/practice_attempt.js",
    "/static/js/practice_history.js",
    "/static/js/teacher_practice.js",
    "/static/js/exam_instructions.js",
    "/static/js/admin_roster.js",
    "/static/images/logo.png",
])
def test_static_files_exist(client, path):
    assert client.get(path).status_code == 200

"""The frontend pages are wired into Flask: right page per role, role checks, static files."""
import pytest

from tests.conftest import ADMIN, STUDENT, TEACHER


def test_privacy_notice_is_public_and_lists_real_data_practice(client):
    page = client.get("/privacy")
    assert page.status_code == 200
    assert b"Privacy notice" in page.data
    assert b"Account identity" in page.data
    assert b"Integrity events" in page.data
    assert b"Similarity records" in page.data
    assert b"Your rights" in page.data


def test_landing_page_links_to_privacy_notice(client):
    page = client.get("/")
    assert page.status_code == 200
    assert b'href="/privacy"' in page.data


def test_accessibility_statement_is_public(client):
    page = client.get("/accessibility")
    assert page.status_code == 200
    assert b"Accessibility statement" in page.data
    assert b"WCAG 2.2 Level AA" in page.data


def test_landing_page_links_to_accessibility_statement(client):
    page = client.get("/")
    assert page.status_code == 200
    assert b'href="/accessibility"' in page.data


@pytest.mark.parametrize("role", (STUDENT, TEACHER, ADMIN))
def test_signed_in_roles_can_read_privacy_notice(client, login, role):
    login(role)
    page = client.get("/privacy")
    assert page.status_code == 200
    assert b'href="/privacy"' in page.data


@pytest.mark.parametrize("role", (STUDENT, TEACHER, ADMIN))
def test_account_menu_links_to_privacy_and_accessibility(client, login, role):
    login(role)
    page = client.get("/", follow_redirects=True).data
    assert b'href="/privacy"' in page
    assert b'href="/accessibility"' in page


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


def test_teacher_dashboard_sidebar_lists_teacher_sections(client, login):
    login(TEACHER)
    page = client.get("/teacher/dashboard").data
    for label in (b"Dashboard", b"Question Bank", b"Live Monitor",
                  b"Grading &amp; Overrides", b"Classes &amp; Roster", b"Homework"):
        assert label in page
    assert b"My Exams" not in page
    assert b'id="navExams"' not in page
    assert b'id="navMonitor"' in page
    assert b'id="newExamBtn"' in page
    assert b"4 active" not in page
    assert b"3 pending" not in page   # no made-up counts in the sidebar


def test_login_page_says_who_resets_passwords(client):
    page = client.get("/login").get_data(as_text=True)
    assert 'id="login-help"' in page
    assert "Ask" in page and "admin" in page


def test_teacher_header_shows_only_logo_and_account(client, login):
    login(TEACHER)
    page = client.get("/teacher/dashboard").data
    assert b"images/logo.png" in page
    assert b"Test Teacher (teacher)" in page
    assert b"Log out" in page
    assert b">Dashboard</a>" not in page


def test_teacher_sidebar_links_to_the_teacher_pages(client, login):
    login(TEACHER)
    page = client.get("/teacher/dashboard").data
    for href in (b'href="/teacher/dashboard"',
                 b'href="/teacher/question-bank"', b'href="/teacher/grading"',
                 b'href="/teacher/classes"', b'href="/teacher/homework"'):
        assert href in page
    assert b'href="/teacher/dashboard#exams"' not in page
    assert b'href="#"' not in page


def test_teacher_question_bank_page_lists_own_questions(client, login, app):
    login(TEACHER)
    response = client.get("/teacher/question-bank")
    assert response.status_code == 200
    data = response.data
    assert b"Question Bank" in data
    assert b'id="sideNav"' in data
    assert b"teacher_dashboard.css" in data
    assert b'aria-current="page"' in data


def test_teacher_grading_and_classes_pages_open_for_a_teacher(client, login):
    login(TEACHER)
    for url, heading in (("/teacher/grading", b"Grading &amp; Overrides"),
                         ("/teacher/classes", b"Classes &amp; Roster")):
        page = client.get(url)
        assert page.status_code == 200
        assert heading in page.data
        assert b'id="sideNav"' in page.data


def test_teacher_pages_are_teacher_only(client, login):
    login(STUDENT)
    for url in ("/teacher/question-bank", "/teacher/grading", "/teacher/classes"):
        assert client.get(url).status_code == 403
    login(ADMIN)
    for url in ("/teacher/question-bank", "/teacher/grading", "/teacher/classes"):
        assert client.get(url).status_code == 403


def test_student_sidebar_links_to_the_student_pages(client, login):
    login(STUDENT)
    page = client.get("/student/dashboard").data
    for href in (b'href="/student/dashboard"', b'href="/student/exams"',
                 b'href="/student/classes"', b'href="/practice"',
                 b'href="/practice/history"', b'href="/student/submissions"',
                 b'href="/student/discussion"'):
        assert href in page
    assert b'href="#"' not in page


def test_student_subpages_open_with_the_student_sidebar(client, login):
    login(STUDENT)
    for url, heading in (("/student/classes", b"<h1>My Classes</h1>"),
                         ("/student/practice", b"<h1>Practice &amp; Homework</h1>"),
                         ("/student/submissions", b"<h1>Submissions &amp; Feedback</h1>"),
                         ("/student/discussion", b"<h1>Discussion</h1>")):
        page = client.get(url)
        assert page.status_code == 200
        assert heading in page.data
        assert b'id="sideNav"' in page.data
        assert b'aria-current="page"' in page.data


def test_student_subpages_are_student_only(client, login):
    login(TEACHER)
    for url in ("/student/classes", "/student/practice", "/student/submissions",
                "/student/discussion"):
        assert client.get(url).status_code == 403


def test_student_lands_on_the_student_dashboard(client, login):
    login(STUDENT)
    response = client.get("/")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/student/dashboard")
    page = client.get("/student/dashboard")
    assert page.status_code == 200
    assert b"Dashboard" in page.data


def test_student_dashboard_has_the_available_exams_section(client, login):
    login(STUDENT)
    page = client.get("/student/dashboard").data
    assert b"Your exams" in page
    assert b'id="examRows"' in page
    assert b"/api/student/exams" in client.get(
        "/static/js/student_dashboard.js").data


def test_student_dashboard_sidebar_lists_student_sections(client, login):
    login(STUDENT)
    page = client.get("/student/dashboard").data
    for label in (b"Dashboard", b"My Exams", b"My Classes", b"Practice &amp; Homework",
                  b"Submissions &amp; Feedback", b"Discussion"):
        assert label in page


def test_student_header_shows_logo_and_account(client, login):
    login(STUDENT)
    page = client.get("/student/dashboard").data
    assert b"images/logo.png" in page
    assert b"Test Student (student)" in page
    assert b"Log out" in page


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


def test_admin_dashboard_renders_inside_the_dashboard_shell(client, login):
    login(ADMIN)
    page = client.get("/admin/dashboard")
    assert page.status_code == 200
    data = page.data
    for label in (b"Dashboard", b"Users", b"Classes", b"Roster Upload", b"Audit Log"):
        assert label in data
    assert b"images/logo.png" in data
    assert b"Test Admin (admin)" in data
    assert b"Log out" in data


def test_admin_pages_show_the_admin_sidebar(client, login):
    login(ADMIN)
    for url in ("/admin/users", "/admin/classes", "/admin/roster"):
        data = client.get(url).data
        assert b'id="sideNav"' in data
        assert b"admin_dashboard.css" in data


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


def test_avatar_needs_sign_in(client, user_id):
    response = client.get(f"/avatars/{user_id(TEACHER)}.svg")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_avatar_route_returns_initials_svg(client, login, user_id):
    login(STUDENT)
    response = client.get(f"/avatars/{user_id(TEACHER)}.svg")
    assert response.status_code == 200
    assert response.mimetype == "image/svg+xml"
    assert response.data.startswith(b"<svg")
    assert b">TT</text>" in response.data


def test_avatar_route_unknown_user_is_404(client, login):
    login(STUDENT)
    assert client.get("/avatars/999999.svg").status_code == 404


def test_logged_in_header_shows_the_users_avatar(client, login, user_id):
    login(TEACHER)
    page = client.get("/teacher/dashboard").data
    assert f"/avatars/{user_id(TEACHER)}.svg".encode() in page


@pytest.mark.parametrize("path", [
    "/static/css/app.css",
    "/static/css/login.css",
    "/static/css/landing.css",
    "/static/css/teacher_dashboard.css",
    "/static/css/student_dashboard.css",
    "/static/css/student_exams.css",
    "/static/css/practice_bank.css",
    "/static/css/practice_history.css",
    "/static/css/teacher_practice.css",
    "/static/css/homework.css",
    "/static/css/exam_instructions.css",
    "/static/css/discussion.css",
    "/static/css/roster.css",
    "/static/css/profile_photo.css",
    "/static/js/profile_photo.js",
    "/static/css/live_monitor.css",
    "/static/css/results.css",
    "/static/css/practice_author.css",
    "/static/css/teacher_moderation.css",
    "/static/css/homework.css",
    "/static/js/login.js",
    "/static/js/landing.js",
    "/static/js/teacher_dashboard.js",
    "/static/js/student_dashboard.js",
    "/static/js/student_exams.js",
    "/static/js/practice_bank.js",
    "/static/js/practice_history.js",
    "/static/js/teacher_practice.js",
    "/static/js/homework_form.js",
    "/static/js/exam_instructions.js",
    "/static/js/discussion.js",
    "/static/js/admin_roster.js",
    "/static/js/live_monitor.js",
    "/static/js/results.js",
    "/static/js/test_rows.js",
    "/static/images/logo.png",
])
def test_static_files_exist(client, path):
    assert client.get(path).status_code == 200


def test_landing_page_is_not_python_only_but_says_what_works_today(client):
    page = client.get("/").get_data(as_text=True)
    assert "<h1>Coding exams that grade fairly</h1>" in page
    available = page.split("<dt>Available now</dt>")[1].split("</div>")[0]
    assert "Python 3" in available
    assert "Java" not in available      # installed in Judge0, but CodeExam can't grade it yet

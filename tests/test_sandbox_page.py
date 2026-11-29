"""US-21 frontend: the admin Sandbox check page and the shared test-result block. Judge0 is faked."""
import pytest

from app.controllers import admin_controller
from app.models.user import User
from app.services.judge0_client import Judge0Unavailable
from app.services.sandbox import TestRunResult
from tests.conftest import STUDENT, TEACHER

ADMIN = {"name": "Test Admin", "email": "admin@test.local", "password": "admin-pass-1"}


@pytest.fixture
def admin(app):
    with app.app_context():
        User.create(ADMIN["name"], ADMIN["email"], ADMIN["password"], "admin")
    return ADMIN


class FakeClient:
    def __init__(self, alive):
        self.alive = alive

    def is_alive(self):
        return self.alive


@pytest.fixture
def judge0(monkeypatch):
    """Fake Judge0: set .alive, .result or .error before calling the page."""
    state = type("State", (), {"alive": True, "result": None, "error": None, "calls": []})()

    def fake_run_tests(code, tests, **kwargs):
        state.calls.append((code, tests))
        if state.error:
            raise state.error
        return [state.result]

    monkeypatch.setattr(admin_controller, "run_tests", fake_run_tests)
    monkeypatch.setattr(admin_controller.Judge0Client, "from_config",
                        classmethod(lambda cls, cfg: FakeClient(state.alive)))
    return state


def result(status="Accepted", stdout="5\n", stderr=""):
    return TestRunResult("manual", status, stdout, stderr, 12, 9000, "tok")


# ---- who can open it ------------------------------------------------------------------------------
def test_visitor_is_sent_to_login(client):
    response = client.get("/admin/sandbox")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


@pytest.mark.parametrize("person", [TEACHER, STUDENT])
def test_teachers_and_students_get_403(client, login, person):
    login(person)
    assert client.get("/admin/sandbox").status_code == 403


def test_admin_sees_the_form_and_judge0_state(client, login, admin, judge0):
    login(admin)
    page = client.get("/admin/sandbox")
    assert page.status_code == 200
    html = page.data
    assert b"Sandbox check" in html
    assert b'name="code"' in html and b'name="stdin"' in html and b'name="csrf_token"' in html
    assert b"Judge0 is running" in html
    assert b"network off" in html
    assert b"/static/js/sandbox_check.js" in html


def test_admin_sees_when_judge0_is_down(client, login, admin, judge0):
    judge0.alive = False
    login(admin)
    assert b"Judge0 is not reachable" in client.get("/admin/sandbox").data


def test_admin_nav_and_home_link_to_the_page(client, login, admin, judge0):
    login(admin)
    home = client.get("/").data
    assert b'href="/admin/sandbox"' in home


# ---- running code ---------------------------------------------------------------------------------
def test_running_shows_the_result_block(client, login, admin, judge0):
    judge0.result = result()
    login(admin)
    page = client.post("/admin/sandbox", data={"code": "print(5)", "stdin": "", "expected": "5"}).data
    assert b"status-badge status-accepted" in page
    assert b"12 ms" in page and b"9000 KB" in page
    code, tests = judge0.calls[0]
    assert code == "print(5)"
    assert tests[0].expected_output == "5"


def test_empty_expected_output_means_just_run(client, login, admin, judge0):
    judge0.result = result()
    login(admin)
    client.post("/admin/sandbox", data={"code": "print(5)", "stdin": "", "expected": "  "})
    assert judge0.calls[0][1][0].expected_output is None


@pytest.mark.parametrize("status, css", [
    ("Wrong Answer", b"status-wrong-answer"), ("Time Limit", b"status-time-limit"),
    ("Memory Limit", b"status-memory-limit"), ("Compile Error", b"status-compile-error"),
    ("Runtime Error", b"status-runtime-error"), ("Internal Error", b"status-internal-error"),
])
def test_every_status_has_its_own_badge(client, login, admin, judge0, status, css):
    judge0.result = result(status=status, stderr="boom")
    login(admin)
    page = client.post("/admin/sandbox", data={"code": "x", "stdin": "", "expected": ""}).data
    assert css in page
    assert b"Errors (stderr)" in page


def test_student_output_is_escaped(client, login, admin, judge0):
    judge0.result = result(stdout="<script>alert(1)</script>")
    login(admin)
    page = client.post("/admin/sandbox", data={"code": "x", "stdin": "", "expected": ""}).data
    assert b"<script>alert(1)</script>" not in page
    assert b"&lt;script&gt;alert(1)&lt;/script&gt;" in page


def test_judge0_down_shows_a_friendly_message(client, login, admin, judge0):
    judge0.error = Judge0Unavailable("Cannot reach Judge0")
    login(admin)
    page = client.post("/admin/sandbox", data={"code": "print(1)", "stdin": "", "expected": ""})
    assert page.status_code == 200
    assert b"Could not run the code" in page.data


def test_empty_code_is_refused_without_calling_judge0(client, login, admin, judge0):
    login(admin)
    page = client.post("/admin/sandbox", data={"code": "   ", "stdin": "", "expected": ""}).data
    assert b"Write some code first." in page
    assert judge0.calls == []


def test_hidden_tests_can_hide_output(app):
    """Students may see a hidden test's status, never its output (used later by US-15/US-23)."""
    with app.test_request_context():
        from flask import render_template_string
        html = render_template_string(
            '{% with show_output = false %}{% include "partials/_test_result.html" %}{% endwith %}',
            result=result(stdout="SECRET-OUTPUT"))
    assert "status-accepted" in html
    assert "SECRET-OUTPUT" not in html

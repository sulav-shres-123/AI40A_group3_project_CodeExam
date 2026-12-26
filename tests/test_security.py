"""Login limits, security headers, safe CSV export and the production server settings."""
import csv
import io
import re

from app.controllers.teacher_controller import _csv_text
from app.services import rate_limit
from app.services.rate_limit import RateLimiter
from tests.conftest import STUDENT, TEACHER


def fail_login(client, email, times=1, address="10.0.0.1"):
    for _ in range(times):
        response = client.post("/login", data={"email": email, "password": "wrong"},
                               environ_base={"REMOTE_ADDR": address})
    return response


# ---------- password guessing ----------

def test_too_many_failed_logins_must_wait_even_with_the_right_password(client):
    assert fail_login(client, STUDENT["email"], 5).status_code == 401
    response = client.post("/login", data={"email": STUDENT["email"],
                                           "password": STUDENT["password"]},
                           environ_base={"REMOTE_ADDR": "10.0.0.1"})
    assert response.status_code == 429
    assert 0 < int(response.headers["Retry-After"]) <= 300
    assert b"Too many failed attempts" in response.data
    assert client.get("/student/dashboard").status_code == 302      # still logged out


def test_the_limit_does_not_reveal_which_emails_exist(client):
    known = fail_login(client, STUDENT["email"], 6)
    unknown = fail_login(client, "nobody@test.local", 6)
    assert known.status_code == unknown.status_code == 429
    strip = lambda page: re.sub(rb'(value|nonce|content)="[^"]*"', b"", page.data)
    assert strip(known) == strip(unknown)


def test_guessing_from_one_address_does_not_lock_the_student_out_elsewhere(client):
    fail_login(client, STUDENT["email"], 6, address="10.0.0.66")
    response = client.post("/login", data={"email": STUDENT["email"],
                                           "password": STUDENT["password"]},
                           environ_base={"REMOTE_ADDR": "10.0.0.2"})
    assert response.status_code == 302


def test_one_address_trying_many_emails_is_stopped(app, client):
    app.config["LOGIN_FAIL_LIMIT_PER_ADDRESS"] = 8
    for number in range(8):
        assert fail_login(client, f"guess{number}@test.local").status_code == 401
    assert fail_login(client, "one-more@test.local").status_code == 429


def test_a_successful_login_clears_the_failures(client):
    fail_login(client, STUDENT["email"], 4, address="127.0.0.1")
    good = {"email": STUDENT["email"], "password": STUDENT["password"]}
    assert client.post("/login", data=good).status_code == 302
    assert fail_login(client, STUDENT["email"], 4, address="127.0.0.1").status_code == 401


def test_the_limiter_forgets_old_keys(monkeypatch):
    monkeypatch.setattr(rate_limit, "MAX_KEYS", 3)
    now = [0.0]
    limiter = RateLimiter(limit=1, window=10, clock=lambda: now[0])
    for key in "abc":
        limiter.hit(key)
    assert limiter.wait("a") == 10
    now[0] = 11.0
    limiter.hit("d")
    assert set(limiter._hits) == {"d"}
    assert limiter.wait("a") == 0


# ---------- headers ----------

def test_every_page_has_the_security_headers(client):
    for path in ("/login", "/static/css/app.css", "/no-such-page", "/api/exams"):
        headers = client.get(path).headers
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert headers["X-Frame-Options"] == "DENY"
        assert headers["Referrer-Policy"] == "same-origin"
        policy = headers["Content-Security-Policy"]
        assert "frame-ancestors 'none'" in policy and "object-src 'none'" in policy
        script = next(part for part in policy.split("; ") if part.startswith("script-src"))
        assert "unsafe" not in script and "http" not in script


def test_inline_scripts_carry_this_responses_nonce(client):
    first, second = client.get("/login"), client.get("/login")
    nonces = []
    for response in (first, second):
        nonce = re.search(r"'nonce-([^']+)'", response.headers["Content-Security-Policy"])[1]
        page = response.get_data(as_text=True)
        inline = re.findall(r"<script(?![^>]*\bsrc=)([^>]*)>", page)
        assert inline and all(f'nonce="{nonce}"' in tag for tag in inline)
        nonces.append(nonce)
    assert nonces[0] != nonces[1]


def test_only_the_console_files_may_use_the_cdn(client):
    policy = client.get("/static/js/python_worker.js").headers["Content-Security-Policy"]
    assert "https://cdn.jsdelivr.net" in policy and "'wasm-unsafe-eval'" in policy
    assert "jsdelivr" not in client.get("/login").headers["Content-Security-Policy"]


def test_hsts_is_sent_only_over_https(client):
    assert "Strict-Transport-Security" not in client.get("/login").headers
    secure = client.get("/login", base_url="https://localhost")
    assert "max-age=" in secure.headers["Strict-Transport-Security"]


# ---------- CSV export ----------

def test_csv_text_cannot_become_a_formula():
    for text in ('=HYPERLINK("http://evil")', "+1", "-1", "@SUM(A1)", "\t=1", "\r=1"):
        assert _csv_text(text) == "'" + text
    assert _csv_text("Sita Sharma") == "Sita Sharma"
    assert _csv_text(None) == ""


def test_exported_results_neutralise_a_formula_name(app, client, login, user_id):
    from app.database import get_db
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    with app.app_context(), get_db().transaction() as db:
        db.execute("UPDATE users SET name = '=1+1' WHERE id = %s", (student,))
        db.execute("INSERT INTO classes (id, name, section, teacher_id) VALUES (1, 'P', 'A', %s)",
                   (teacher,))
        db.execute("INSERT INTO class_students (class_id, student_id) VALUES (1, %s)", (student,))
        db.execute("INSERT INTO exams (id, title, teacher_id, duration_minutes, language, status) "
                   "VALUES (1, 'E', %s, 30, 'python', 'published')", (teacher,))
        db.execute("INSERT INTO exam_classes (exam_id, class_id) VALUES (1, 1)")
    login(TEACHER)
    response = client.get("/teacher/exams/1/export.csv")
    assert response.status_code == 200, response.get_data(as_text=True)[-600:]
    rows = list(csv.reader(io.StringIO(response.get_data(as_text=True))))
    assert [row[0] for row in rows[1:]] == ["'=1+1"]


# ---------- production server ----------

def test_the_production_server_only_listens_locally_and_trusts_only_the_local_proxy():
    import pytest
    pytest.importorskip("waitress")
    from serve import server_options
    options = server_options()
    assert options["host"] == options["trusted_proxy"] == "127.0.0.1"
    assert options["clear_untrusted_proxy_headers"] is True

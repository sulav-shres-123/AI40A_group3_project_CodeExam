"""US-27: live dashboard of each student's progress and integrity flags during an exam.

The monitor lists every assigned student (including not started), polls every few seconds,
breaks flags down by event type, sorts by flag count, and is limited to the exam's teacher
and admins. Integrity events are posted by students on their own active session.
"""
import re
from datetime import datetime, timedelta

import pytest

from app.database import get_db
from app.models.exam import Exam
from app.models.exam_session import ExamSession
from app.models.integrity_event import IntegrityEvent
from app.models.question import Question
from app.models.school_class import SchoolClass
from app.models.submission import Submission
from tests.conftest import ADMIN, STUDENT, TEACHER

OPENS = datetime(2026, 12, 10, 9, 0)
CLOSES = datetime(2026, 12, 10, 12, 0)
START = datetime(2026, 12, 10, 9, 10)
DEADLINE = START + timedelta(minutes=60)          # 10:10
NOW = START + timedelta(minutes=20)               # 09:30, mid-exam


def set_now(monkeypatch, moment):
    monkeypatch.setattr("app.services.clock.now", lambda: moment)


def monitor_url(world):
    return f"/api/exams/{world['exam']}/monitor"


def monitor_page_url(world):
    return f"/teacher/exams/{world['exam']}/monitor"


def events_url(world, session_id=None):
    return f"/api/sessions/{session_id or world['session']}/events"


def student_row(body, student_id):
    return next(row for row in body["students"] if row["student_id"] == student_id)


def login_other_teacher(client, app, world):
    with app.app_context():
        email = get_db().fetch_one("SELECT email FROM users WHERE id = %s",
                                   (world["other_teacher"],))["email"]
    client.post("/login", data={"email": email, "password": "extra-pass-1"})


@pytest.fixture
def world(app, user_id, make_user, monkeypatch):
    """Published 60-minute exam with two questions, assigned to one class holding
    STUDENT and other_student. STUDENT started at 09:10 (deadline 10:10); the clock is
    09:30. other_student has not started. other_teacher does not own the exam."""
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    other_teacher = make_user("teacher")
    other_student = make_user("student")
    with app.app_context():
        exam = Exam.create(teacher, "Data Structures Midterm", 60,
                           opens_at=OPENS, closes_at=CLOSES, status="published")
        q1 = Question.create(exam.id, teacher, "Reverse", "Reverse it", "", points=10)
        q2 = Question.create(exam.id, teacher, "Valid", "Check it", "", points=10)
        class_a = SchoolClass.create("CS200", "A", teacher)
        class_a.add_student(student)
        class_a.add_student(other_student)
        exam.set_classes([class_a.id])
        session = ExamSession.create(exam.id, student, START, DEADLINE)
    set_now(monkeypatch, NOW)
    return {
        "exam": exam.id,
        "questions": [q1.id, q2.id],
        "class_id": class_a.id,
        "student": student,
        "other_student": other_student,
        "teacher": teacher,
        "other_teacher": other_teacher,
        "session": session.id,
    }


# ---------- acceptance: 25 assigned students, progress, time left, flags ----------

def test_live_monitor_lists_every_assigned_student_with_progress_and_flags(
        client, login, world, app, make_user):
    extras = [make_user("student") for _ in range(23)]     # 2 + 23 = 25 assigned
    with app.app_context():
        class_a = SchoolClass.find_by_id(world["class_id"])
        for student_id in extras:
            class_a.add_student(student_id)
        # Two submissions for one question still count as one question submitted.
        Submission.create(world["session"], world["questions"][0], "print(1)", NOW)
        Submission.create(world["session"], world["questions"][0], "print(2)", NOW)
        IntegrityEvent.create(world["session"], "tab_blur", "first switch")
        IntegrityEvent.create(world["session"], "tab_blur", "second switch")
        IntegrityEvent.create(world["session"], "paste_attempt", "pasted code")
        IntegrityEvent.create(world["session"], "fullscreen_exit", None)

    login(TEACHER)
    response = client.get(monitor_url(world))
    assert response.status_code == 200
    body = response.get_json()
    assert body["exam"]["id"] == world["exam"]
    assert body["exam"]["title"] == "Data Structures Midterm"
    assert body["exam"]["question_count"] == 2
    assert body["poll_seconds"] == 5
    assert body["server_now"] == NOW.isoformat()
    assert len(body["students"]) == 25
    assert len({row["student_id"] for row in body["students"]}) == 25

    me = student_row(body, world["student"])
    assert me["status"] == "active"
    assert me["session_id"] == world["session"]
    assert me["questions_submitted"] == 1
    assert me["questions_total"] == 2
    assert me["questions_saved"] == 0          # no code_snapshots in this world
    assert me["seconds_left"] == 40 * 60
    assert me["flag_count"] == 4
    assert me["flags_by_type"] == {
        "tab_blur": 2, "fullscreen_exit": 1, "paste_attempt": 1,
    }

    not_started = student_row(body, world["other_student"])
    assert not_started["status"] == "not_started"
    assert not_started["session_id"] is None
    assert not_started["started_at"] is None
    assert not_started["deadline_at"] is None
    assert not_started["questions_submitted"] == 0
    assert not_started["questions_saved"] == 0
    assert not_started["seconds_left"] == 0
    assert not_started["flag_count"] == 0
    assert not_started["flags_by_type"] == {}
    assert sum(1 for row in body["students"] if row["status"] == "not_started") == 24


def test_monitor_shows_submitted_and_expired_sessions(client, login, world, app, monkeypatch):
    with app.app_context():
        other_session = ExamSession.create(world["exam"], world["other_student"], START, DEADLINE)
        Submission.create(other_session.id, world["questions"][0], "x", NOW)
        other_session.save(status="submitted", submitted_at=NOW)
    set_now(monkeypatch, DEADLINE + timedelta(minutes=1))
    login(TEACHER)
    body = client.get(monitor_url(world)).get_json()

    expired = student_row(body, world["student"])
    assert expired["status"] == "expired"
    assert expired["seconds_left"] == 0

    submitted = student_row(body, world["other_student"])
    assert submitted["status"] == "submitted"
    assert submitted["questions_submitted"] == 1
    assert submitted["questions_total"] == 2
    assert submitted["seconds_left"] == 0


def test_monitor_time_remaining_follows_the_granted_deadline(client, login, world, app):
    with app.app_context():
        session = ExamSession.find_by_id(world["session"])
        session.save(deadline_at=DEADLINE + timedelta(minutes=20))   # 10:30 after extension
    login(TEACHER)
    body = client.get(monitor_url(world)).get_json()
    assert student_row(body, world["student"])["seconds_left"] == 60 * 60


# ---------- access: only the exam's teacher and admins ----------

def test_monitor_api_access_is_owner_teacher_and_admins_only(client, login, world, app):
    url = monitor_url(world)
    assert client.get(url).status_code == 401

    login(STUDENT)
    assert client.get(url).status_code == 403
    client.post("/logout")

    login_other_teacher(client, app, world)
    assert client.get(url).status_code == 403
    client.post("/logout")

    login(TEACHER)
    assert client.get(url).status_code == 200
    assert client.get("/api/exams/999999/monitor").status_code == 404
    client.post("/logout")

    login(ADMIN)
    assert client.get(url).status_code == 200


def test_monitor_page_access_and_content(client, login, world, app):
    url = monitor_page_url(world)
    anonymous = client.get(url)
    assert anonymous.status_code == 302
    assert "/login" in anonymous.headers["Location"]

    login(STUDENT)
    assert client.get(url).status_code == 403
    client.post("/logout")

    login_other_teacher(client, app, world)
    assert client.get(url).status_code == 403
    client.post("/logout")

    login(TEACHER)
    response = client.get(url)
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "Live monitor" in page
    assert "Data Structures Midterm" in page
    assert "not evidence of cheating" in page
    assert 'id="monitorRows"' in page
    assert "Session status" in page
    assert "Answers saved or submitted" in page
    assert "Time remaining" in page
    assert "Flag count" in page
    assert "live_monitor.js" in page
    assert 'id="sideNav"' in page
    assert "teacher_dashboard.css" in page
    assert "live_monitor.css" in page
    assert client.get("/teacher/exams/999999/monitor").status_code == 404
    client.post("/logout")

    login(ADMIN)
    assert client.get(url).status_code == 200


def test_monitor_exam_switcher_lists_teacher_exams_across_classes(
        client, login, world, app):
    with app.app_context():
        other_exam = Exam.create(world["teacher"], "Algorithms Final", 90,
                                 opens_at=OPENS, closes_at=CLOSES, status="published")
        other_class = SchoolClass.create("CS300", "B", world["teacher"])
        other_class.add_student(world["student"])
        other_exam.set_classes([other_class.id])
        Exam.create(world["other_teacher"], "Other Teacher Exam", 30,
                    opens_at=OPENS, closes_at=CLOSES, status="published")

    login(TEACHER)
    page = client.get(monitor_page_url(world)).get_data(as_text=True)
    assert 'id="examSwitcher"' in page
    assert "Switch exam" in page
    assert "Data Structures Midterm" in page
    assert "CS200 A" in page
    assert "Algorithms Final" in page
    assert "CS300 B" in page
    assert f"/teacher/exams/{other_exam.id}/monitor" in page
    assert f"/teacher/exams/{world['exam']}/monitor" in page
    assert "Other Teacher Exam" not in page


def test_monitor_exam_switcher_admin_lists_every_exam(client, login, world, app):
    with app.app_context():
        other_exam = Exam.create(world["other_teacher"], "Other Teacher Exam", 45,
                                 opens_at=OPENS, closes_at=CLOSES, status="published")

    login(ADMIN)
    page = client.get(monitor_page_url(world)).get_data(as_text=True)
    assert "Data Structures Midterm" in page
    assert "Other Teacher Exam" in page
    assert f"/teacher/exams/{other_exam.id}/monitor" in page


# ---------- student integrity events ----------

def test_student_records_integrity_event_and_monitor_breaks_it_down(
        client, login, world, app):
    login(STUDENT)
    response = client.post(events_url(world), json={
        "event_type": "tab_blur",
        "detail": "Switched tab",
        "occurred_at": "1999-01-01T00:00:00",     # ignored: server clock wins
    })
    assert response.status_code == 201
    body = response.get_json()
    assert body["session_id"] == world["session"]
    assert body["event_type"] == "tab_blur"
    assert body["detail"] == "Switched tab"
    assert body["occurred_at"] == NOW.isoformat()

    with app.app_context():
        event = IntegrityEvent.find_by_id(body["id"])
        assert event.session_id == world["session"]
        assert event.occurred_at == NOW

    second = client.post(events_url(world), json={"event_type": "fullscreen_exit"})
    assert second.status_code == 201
    assert second.get_json()["detail"] is None

    client.post("/logout")
    login(TEACHER)
    teacher_body = client.get(monitor_url(world)).get_json()
    row = student_row(teacher_body, world["student"])
    assert row["flag_count"] == 2
    assert row["flags_by_type"] == {"tab_blur": 1, "fullscreen_exit": 1}


def test_event_payload_validation(client, login, world, app):
    login(STUDENT)
    url = events_url(world)
    invalid_payloads = [
        {},
        {"event_type": "unknown"},
        {"event_type": "tab_blur", "detail": 123},
        {"event_type": "tab_blur", "detail": "x" * 256},
    ]
    for payload in invalid_payloads:
        response = client.post(url, json=payload)
        assert response.status_code == 400
        assert "fields" in response.get_json()

    response = client.post(url, data="not-json", content_type="application/json")
    assert response.status_code == 400

    with app.app_context():
        assert IntegrityEvent.count_where(session_id=world["session"]) == 0


def test_event_requires_own_active_session_and_student_role(
        client, login, world, app, monkeypatch):
    with app.app_context():
        other_session = ExamSession.create(world["exam"], world["other_student"], START, DEADLINE)
    url = events_url(world)

    assert client.post(url, json={"event_type": "tab_blur"}).status_code == 401

    login(TEACHER)
    assert client.post(url, json={"event_type": "tab_blur"}).status_code == 403
    client.post("/logout")

    login(STUDENT)
    assert client.post(url, json={"event_type": "tab_blur"}).status_code == 201
    assert client.post(events_url(world, other_session.id),
                       json={"event_type": "tab_blur"}).status_code == 403
    assert client.post("/api/sessions/999999/events",
                       json={"event_type": "tab_blur"}).status_code == 404

    with app.app_context():
        session = ExamSession.find_by_id(world["session"])
        session.save(status="submitted", submitted_at=NOW)
    assert client.post(url, json={"event_type": "tab_blur"}).status_code == 409

    with app.app_context():
        ExamSession.find_by_id(world["session"]).save(status="active")
    set_now(monkeypatch, DEADLINE)
    assert client.post(url, json={"event_type": "tab_blur"}).status_code == 409


# ---------- page scripts: polling, breakdown, sorting, disclaimer, capture ----------

def test_live_monitor_script_polls_breaks_down_flags_and_sorts(client):
    js = client.get("/static/js/live_monitor.js").get_data(as_text=True)
    for token in (
        "/api/exams/",
        "/monitor",
        "POLL_INTERVAL_MS = 5000",
        "setInterval(refresh, POLL_INTERVAL_MS)",
        'data-act="flags"',
        "flags_by_type",
        "flag-breakdown",
        "flagSort",
        "aria-sort",
        "Not started",
        "examSwitcher",
        "window.location.href = examSwitcher.value",
    ):
        assert token in js
    css = client.get("/static/css/live_monitor.css").get_data(as_text=True)
    assert ".flag-breakdown" in css
    assert ".is-not-started" in css


def test_teacher_dashboard_links_to_the_live_monitor(client, login):
    login(TEACHER)
    page = client.get("/teacher/dashboard").get_data(as_text=True)
    assert 'id="navMonitor"' in page
    js = client.get("/static/js/teacher_dashboard.js").get_data(as_text=True)
    assert "/teacher/exams/" in js
    assert "/monitor" in js


def monitor_link(client):
    """Where the sidebar's Live Monitor link goes, as the teacher sees it on the dashboard."""
    page = client.get("/teacher/dashboard").get_data(as_text=True)
    return re.search(r'id="navMonitor" href="([^"]*)"', page).group(1)


def test_sidebar_opens_the_live_exam(client, login, world):
    login(TEACHER)
    assert monitor_link(client) == monitor_page_url(world)


def test_sidebar_opens_the_latest_exam_when_none_is_live(client, login, world, monkeypatch):
    # The link used to go back to the dashboard here, so clicking it did nothing.
    set_now(monkeypatch, CLOSES + timedelta(days=1))
    login(TEACHER)
    assert monitor_link(client) == monitor_page_url(world)
    assert client.get(monitor_link(client)).status_code == 200


def test_sidebar_prefers_the_exam_that_ran_over_one_not_open_yet(
        app, client, login, world, user_id, monkeypatch):
    with app.app_context():
        Exam.create(user_id(TEACHER), "Next week", 60, opens_at=CLOSES + timedelta(days=7),
                    closes_at=CLOSES + timedelta(days=8), status="published")
    set_now(monkeypatch, CLOSES + timedelta(days=1))
    login(TEACHER)
    assert monitor_link(client) == monitor_page_url(world)


def test_sidebar_never_opens_another_teachers_exam(app, client, world, monkeypatch):
    set_now(monkeypatch, CLOSES + timedelta(days=1))
    login_other_teacher(client, app, world)
    assert monitor_link(client) == "/teacher/dashboard"


def test_student_workspace_reports_monitored_integrity_events(client):
    js = client.get("/static/js/exam_workspace.js").get_data(as_text=True)
    for token in (
        "/events",
        "tab_blur",
        "fullscreen_exit",
        "paste_attempt",
        "visibilitychange",
        'window.addEventListener("blur"',
        "fullscreenchange",
        '"paste"',
        ".monaco-editor",
    ):
        assert token in js


def test_student_workspace_blocks_paste_and_asks_for_fullscreen(client):
    js = client.get("/static/js/exam_workspace.js").get_data(as_text=True)
    for token in ("event.preventDefault()", "stopImmediatePropagation", "requestFullscreen",
                  "showFullscreenGate", "root.inert = true"):
        assert token in js
    # Full screen is required: the cover has one action and no way to carry on without it.
    assert "Continue without it" not in js
    # A browser confirm() box ends full screen, which would be logged against the student.
    assert "window.confirm" not in js

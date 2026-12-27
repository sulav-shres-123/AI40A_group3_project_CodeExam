"""US-09: a teacher grants a specific student extra time (multiplier or extra minutes).

The server recalculates the session deadline from started_at, exam duration and exam close
time, including mid-exam. The student's next sync sees the new deadline, and every
extension is recorded in the audit log with the teacher's ID.
"""
from datetime import datetime, timedelta

import pytest

from app.database import get_db
from app.models.exam import Exam
from app.models.exam_session import ExamSession
from app.models.question import Question
from app.models.school_class import SchoolClass
from tests.conftest import ADMIN, STUDENT, TEACHER

OPENS = datetime(2026, 12, 10, 9, 0)
CLOSES = datetime(2026, 12, 10, 12, 0)
DURATION = 60
START = datetime(2026, 12, 10, 9, 10)
DEADLINE = START + timedelta(minutes=DURATION)          # 10:10
MID = START + timedelta(minutes=20)                     # 09:30, mid-exam
ACTION = "session.extension_granted"


def set_now(monkeypatch, moment):
    monkeypatch.setattr("app.services.clock.now", lambda: moment)


def run_sql(app, sql, params=()):
    with app.app_context():
        db = get_db()
        with db.transaction():
            db.execute(sql, params)


def iso(moment):
    return moment.isoformat()


def extension_url(world):
    return f"/api/sessions/{world['session']}/extension"


def session_row(app, world):
    with app.app_context():
        return get_db().fetch_one(
            "SELECT * FROM exam_sessions WHERE id = %s", (world["session"],))


def granted_extensions(audit_rows):
    return [row for row in audit_rows() if row["action"] == ACTION]


def login_other_teacher(client, app, world):
    with app.app_context():
        email = get_db().fetch_one("SELECT email FROM users WHERE id = %s",
                                   (world["other_teacher"],))["email"]
    client.post("/login", data={"email": email, "password": "extra-pass-1"})


@pytest.fixture
def world(app, user_id, make_user, monkeypatch):
    """A published 60-minute exam (09:00-12:00) with one question, assigned to a class
    holding STUDENT and other_student. STUDENT's session started at 09:10 (deadline 10:10);
    the clock is at 09:30, mid-exam. other_student has not started. other_teacher is a
    teacher who does not own the exam."""
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    other_teacher = make_user("teacher")
    other_student = make_user("student")
    with app.app_context():
        exam = Exam.create(teacher, "Midterm", DURATION, opens_at=OPENS, closes_at=CLOSES,
                           status="published")
        question = Question.create(exam.id, teacher, "Reverse", "Reverse it", "", points=10)
        class_a = SchoolClass.create("CS200", "A", teacher)
        class_a.add_student(student)
        class_a.add_student(other_student)
        db = get_db()
        with db.transaction():
            db.execute("INSERT INTO exam_classes (exam_id, class_id) VALUES (%s, %s)",
                       (exam.id, class_a.id))
        session = ExamSession.create(exam.id, student, START, DEADLINE)
    set_now(monkeypatch, MID)
    return {"exam": exam.id, "question": question.id, "student": student,
            "other_student": other_student, "teacher": teacher,
            "other_teacher": other_teacher, "session": session.id}


# ---------- acceptance: 1.5x multiplier mid-exam ----------

def test_teacher_grants_1_5x_multiplier_mid_exam(client, login, world, app):
    login(TEACHER)
    response = client.post(extension_url(world), json={"time_multiplier": 1.5})
    assert response.status_code == 200
    body = response.get_json()
    new_deadline = START + timedelta(minutes=90)        # 10:10 -> 10:40
    assert body["deadline_at"] == iso(new_deadline)
    assert body["time_multiplier"] == 1.5
    assert body["extra_minutes"] == 0
    assert body["seconds_left"] == int((new_deadline - MID).total_seconds())
    row = session_row(app, world)
    assert row["deadline_at"] == new_deadline
    assert float(row["time_multiplier"]) == 1.5
    assert row["extra_minutes"] == 0


def test_student_countdown_updates_on_next_sync(app, client, login, world, monkeypatch):
    login(TEACHER)
    assert client.post(extension_url(world), json={"time_multiplier": 1.5}).status_code == 200
    client.post("/logout")
    login(STUDENT)

    new_deadline = START + timedelta(minutes=90)
    body = client.get(f"/api/sessions/{world['session']}").get_json()
    assert body["deadline_at"] == iso(new_deadline)
    assert body["seconds_left"] == int((new_deadline - MID).total_seconds())

    # Past the original deadline, the server still accepts the session because the
    # extension moved deadline_at; the countdown sync reports the remaining time.
    set_now(monkeypatch, DEADLINE + timedelta(minutes=5))
    body = client.get(f"/api/sessions/{world['session']}").get_json()
    assert body["seconds_left"] == 25 * 60
    assert client.get(f"/api/sessions/{world['session']}/questions").status_code == 200

    set_now(monkeypatch, new_deadline)
    assert client.get(f"/api/sessions/{world['session']}/questions").status_code == 409
    assert client.get(f"/api/sessions/{world['session']}").get_json()["seconds_left"] == 0


@pytest.mark.parametrize("payload, minutes, multiplier, extra", [
    ({"extra_minutes": 20}, 80, 1.0, 20),
    ({"time_multiplier": 1.25}, 75, 1.25, 0),
    ({"time_multiplier": 1.5, "extra_minutes": 10}, 100, 1.5, 10),
])
def test_extension_accepts_extra_minutes_or_multiplier(client, login, world, app,
                                                       payload, minutes, multiplier, extra):
    login(TEACHER)
    response = client.post(extension_url(world), json=payload)
    assert response.status_code == 200
    body = response.get_json()
    assert body["deadline_at"] == iso(START + timedelta(minutes=minutes))
    assert body["time_multiplier"] == multiplier
    assert body["extra_minutes"] == extra
    row = session_row(app, world)
    assert row["deadline_at"] == START + timedelta(minutes=minutes)
    assert float(row["time_multiplier"]) == multiplier
    assert row["extra_minutes"] == extra


def test_extension_never_passes_the_exam_close_time(app, client, login, world):
    closes = START + timedelta(minutes=100)             # 10:50
    with app.app_context():
        Exam.find_by_id(world["exam"]).save(closes_at=closes)
    login(TEACHER)
    response = client.post(extension_url(world), json={"time_multiplier": 2})
    assert response.status_code == 200
    assert response.get_json()["deadline_at"] == iso(closes)


def test_client_time_values_are_ignored(client, login, world, app):
    login(TEACHER)
    response = client.post(extension_url(world), json={
        "time_multiplier": 1.5,
        "started_at": "2030-01-01T00:00:00",
        "deadline_at": "2030-01-01T00:00:00",
    })
    assert response.status_code == 200
    row = session_row(app, world)
    assert row["started_at"] == START
    assert row["deadline_at"] == START + timedelta(minutes=90)


# ---------- audit log ----------

def test_every_extension_is_audited_with_the_teachers_id(client, login, world, audit_rows):
    login(TEACHER)
    assert client.post(extension_url(world), json={"time_multiplier": 1.5}).status_code == 200
    [row] = granted_extensions(audit_rows)
    assert row["actor_id"] == world["teacher"]
    assert row["target_type"] == "session"
    assert row["target_id"] == world["session"]
    assert row["details"] == {
        "exam_id": world["exam"],
        "student_id": world["student"],
        "time_multiplier": 1.5,
        "extra_minutes": 0,
        "old_deadline_at": iso(DEADLINE),
        "new_deadline_at": iso(START + timedelta(minutes=90)),
    }


def test_second_extension_writes_a_second_audit_row(client, login, world, audit_rows):
    login(TEACHER)
    client.post(extension_url(world), json={"time_multiplier": 1.5})
    response = client.post(extension_url(world), json={"extra_minutes": 15})
    assert response.status_code == 200
    rows = granted_extensions(audit_rows)
    assert len(rows) == 2
    assert rows[1]["details"]["new_deadline_at"] == iso(START + timedelta(minutes=105))


# ---------- ended sessions and failures ----------

def test_ended_session_cannot_be_extended(app, client, login, world, monkeypatch, audit_rows):
    login(TEACHER)
    set_now(monkeypatch, DEADLINE)                      # deadline reached
    assert client.post(extension_url(world), json={"extra_minutes": 30}).status_code == 409

    set_now(monkeypatch, MID)
    for status in ("submitted", "expired"):
        run_sql(app, "UPDATE exam_sessions SET status = %s WHERE id = %s",
                (status, world["session"]))
        response = client.post(extension_url(world), json={"extra_minutes": 30})
        assert response.status_code == 409

    row = session_row(app, world)
    assert row["deadline_at"] == DEADLINE
    assert row["extra_minutes"] == 0
    assert granted_extensions(audit_rows) == []


@pytest.mark.parametrize("payload, field", [
    ({}, "time_multiplier"),
    ({"time_multiplier": 0.5}, "time_multiplier"),
    ({"time_multiplier": 0}, "time_multiplier"),
    ({"time_multiplier": -2}, "time_multiplier"),
    ({"time_multiplier": 11}, "time_multiplier"),
    ({"time_multiplier": "fast"}, "time_multiplier"),
    ({"time_multiplier": True}, "time_multiplier"),
    ({"extra_minutes": -1}, "extra_minutes"),
    ({"extra_minutes": 1.5}, "extra_minutes"),
    ({"extra_minutes": 1441}, "extra_minutes"),
    ({"extra_minutes": "ten"}, "extra_minutes"),
])
def test_bad_extension_values_are_refused(client, login, world, app, audit_rows,
                                          payload, field):
    login(TEACHER)
    response = client.post(extension_url(world), json=payload)
    assert response.status_code == 400
    assert field in response.get_json()["fields"]
    row = session_row(app, world)
    assert row["deadline_at"] == DEADLINE
    assert float(row["time_multiplier"]) == 1.0
    assert row["extra_minutes"] == 0
    assert granted_extensions(audit_rows) == []


def test_extension_body_must_be_a_json_object(client, login, world):
    login(TEACHER)
    response = client.post(extension_url(world), json=[1, 2])
    assert response.status_code == 400
    assert response.get_json()["message"] == "Send a JSON object."


# ---------- who may extend ----------

def test_missing_session_is_404(client, login):
    login(TEACHER)
    response = client.post("/api/sessions/999999/extension", json={"time_multiplier": 1.5})
    assert response.status_code == 404
    assert response.get_json()["message"] == "Session not found."


def test_other_teacher_cannot_extend_this_exams_session(app, client, world, audit_rows):
    login_other_teacher(client, app, world)
    response = client.post(extension_url(world), json={"time_multiplier": 1.5})
    assert response.status_code == 403
    assert session_row(app, world)["deadline_at"] == DEADLINE
    assert granted_extensions(audit_rows) == []


def test_extension_requires_a_teacher_role(app, client, login, world):
    assert client.post(extension_url(world), json={"time_multiplier": 1.5}).status_code == 401
    login(STUDENT)
    assert client.post(extension_url(world), json={"time_multiplier": 1.5}).status_code == 403
    client.post("/logout")
    login(ADMIN)
    assert client.post(extension_url(world), json={"time_multiplier": 1.5}).status_code == 403
    client.post("/logout")
    login_other_teacher(client, app, world)
    assert client.post(extension_url(world), json={"time_multiplier": 1.5}).status_code == 403
    assert session_row(app, world)["deadline_at"] == DEADLINE


# ---------- teacher extension panel list ----------

def test_teacher_lists_students_and_sessions_for_the_extension_panel(client, login, world):
    login(TEACHER)
    response = client.get(f"/api/exams/{world['exam']}/sessions")
    assert response.status_code == 200
    body = response.get_json()
    assert body["exam"]["id"] == world["exam"]
    assert body["exam"]["title"] == "Midterm"
    rows = {row["student_id"]: row for row in body["students"]}
    assert set(rows) == {world["student"], world["other_student"]}
    assert rows[world["student"]] == {
        "student_id": world["student"], "name": STUDENT["name"], "email": STUDENT["email"],
        "session_id": world["session"], "status": "active",
        "started_at": iso(START), "deadline_at": iso(DEADLINE),
        "time_multiplier": 1.0, "extra_minutes": 0,
        "seconds_left": int((DEADLINE - MID).total_seconds()), "can_extend": True,
        "can_plan": False,
    }
    idle = rows[world["other_student"]]
    assert idle["session_id"] is None
    assert idle["status"] == "not_started"
    assert idle["started_at"] is None and idle["deadline_at"] is None
    assert idle["time_multiplier"] == 1.0 and idle["extra_minutes"] == 0
    assert idle["seconds_left"] == 0 and idle["can_extend"] is False
    assert idle["can_plan"] is True      # extra time can be set before they start


def test_extension_panel_shows_the_recalculated_deadline(client, login, world):
    login(TEACHER)
    response = client.post(extension_url(world),
                           json={"time_multiplier": 1.5, "extra_minutes": 5})
    assert response.status_code == 200
    rows = client.get(f"/api/exams/{world['exam']}/sessions").get_json()["students"]
    row = next(r for r in rows if r["student_id"] == world["student"])
    new_deadline = START + timedelta(minutes=95)
    assert row["time_multiplier"] == 1.5
    assert row["extra_minutes"] == 5
    assert row["deadline_at"] == iso(new_deadline)
    assert row["seconds_left"] == int((new_deadline - MID).total_seconds())
    assert row["can_extend"] is True


def test_extension_panel_marks_ended_sessions_as_not_extendable(
        app, client, login, world, monkeypatch):
    login(TEACHER)
    set_now(monkeypatch, DEADLINE)
    rows = client.get(f"/api/exams/{world['exam']}/sessions").get_json()["students"]
    row = next(r for r in rows if r["student_id"] == world["student"])
    assert row["can_extend"] is False and row["seconds_left"] == 0

    set_now(monkeypatch, MID)
    run_sql(app, "UPDATE exam_sessions SET status = 'submitted' WHERE id = %s",
            (world["session"],))
    rows = client.get(f"/api/exams/{world['exam']}/sessions").get_json()["students"]
    row = next(r for r in rows if r["student_id"] == world["student"])
    assert row["status"] == "submitted" and row["can_extend"] is False


def test_extension_panel_is_only_for_the_exams_teacher(app, client, login, world):
    url = f"/api/exams/{world['exam']}/sessions"
    assert client.get(url).status_code == 401
    login_other_teacher(client, app, world)
    assert client.get(url).status_code == 403
    client.post("/logout")
    login(STUDENT)
    assert client.get(url).status_code == 403
    client.post("/logout")
    login(ADMIN)
    assert client.get(url).status_code == 403
    client.post("/logout")
    login(TEACHER)
    assert client.get("/api/exams/999999/sessions").status_code == 404


def test_teacher_dashboard_has_the_time_extension_panel(client, login):
    login(TEACHER)
    page = client.get("/teacher/dashboard").get_data(as_text=True)
    assert 'id="extensionsView"' in page
    assert 'id="extList"' in page
    js = client.get("/static/js/teacher_dashboard.js").get_data(as_text=True)
    assert 'data-act="extensions"' in js
    assert "/api/exams/${examId}/sessions" in js
    assert "/api/sessions/${formEl.dataset.sessionId}/extension" in js


def test_extension_page_has_its_own_teacher_only_url(client, login):
    url = "/teacher/dashboard/extension"
    response = client.get(url)
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]
    login(STUDENT)
    assert client.get(url).status_code == 403
    client.post("/logout")
    login(TEACHER)
    response = client.get(url)
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert 'id="extensionsView"' in page
    assert 'id="extExamSelect"' in page
    assert 'id="dashView" hidden' in page
    js = client.get("/static/js/teacher_dashboard.js").get_data(as_text=True)
    assert "/teacher/dashboard/extension?exam=" in js
    assert "initExtensionPage" in js


# ---------- extra time set before the student starts ----------

def plan_url(world, student):
    return f"/api/exams/{world['exam']}/students/{student}/extra-time"


def test_teacher_sets_extra_time_before_the_student_starts(
        app, client, login, world, monkeypatch, audit_rows):
    login(TEACHER)
    response = client.post(plan_url(world, world["other_student"]),
                           json={"time_multiplier": 1.5, "extra_minutes": 5})
    assert response.status_code == 200
    assert response.get_json()["time_multiplier"] == 1.5
    assert audit_rows()[-1]["action"] == "exam.extra_time_planned"

    # The panel shows it for the student who hasn't started.
    rows = {row["student_id"]: row for row in
            client.get(f"/api/exams/{world['exam']}/sessions").get_json()["students"]}
    assert rows[world["other_student"]]["time_multiplier"] == 1.5
    assert rows[world["other_student"]]["extra_minutes"] == 5

    # When they press Start the deadline already includes it: 60 x 1.5 + 5 = 95 minutes.
    from app.services.sessions import start_session
    with app.app_context():
        session, created = start_session(Exam.find_by_id(world["exam"]), world["other_student"])
    assert created
    assert session.deadline_at == MID + timedelta(minutes=95)
    assert float(session.time_multiplier) == 1.5 and session.extra_minutes == 5


def test_setting_extra_time_again_replaces_it(client, login, world):
    login(TEACHER)
    client.post(plan_url(world, world["other_student"]), json={"extra_minutes": 10})
    response = client.post(plan_url(world, world["other_student"]), json={"extra_minutes": 15})
    assert response.get_json()["extra_minutes"] == 15


def test_extra_time_before_start_is_refused_once_started(client, login, world):
    login(TEACHER)
    response = client.post(plan_url(world, world["student"]), json={"extra_minutes": 10})
    assert response.status_code == 409


def test_extra_time_before_start_checks_values_and_owner(app, client, login, world, make_user):
    login(TEACHER)
    bad = client.post(plan_url(world, world["other_student"]), json={"time_multiplier": 0.5})
    assert bad.status_code == 400
    outsider = make_user("student")
    assert client.post(plan_url(world, outsider), json={"extra_minutes": 5}).status_code == 404
    client.post("/logout")
    login_other_teacher(client, app, world)
    assert client.post(plan_url(world, world["other_student"]),
                       json={"extra_minutes": 5}).status_code == 403


# ---------- workspace countdown sync ----------

def test_workspace_timer_syncs_with_the_session_api(client):
    js = client.get("/static/js/exam_workspace.js").get_data(as_text=True)
    assert 'fetch("/api/sessions/" + SESSION_ID' in js
    assert "seconds_left" in js
    assert "setInterval(syncDeadline" in js

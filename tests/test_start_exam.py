"""US-12: a student sees their exams, reads the instructions and starts the exam.

The server sets every time. Tests move the server clock with monkeypatch; nothing the
browser sends changes started_at or deadline_at.
"""
from datetime import datetime, timedelta

import pytest

from app.database import get_db
from app.models.exam import Exam
from app.models.exam_session import ExamSession
from app.models.question import Question
from app.models.school_class import SchoolClass
from app.services.sessions import compute_deadline
from tests.conftest import ADMIN, STUDENT, TEACHER

OPENS = datetime(2026, 12, 10, 9, 0)
CLOSES = datetime(2026, 12, 10, 12, 0)
DURATION = 60
SECRET_STATEMENT = "Reverse the linked list in place"
SECRET_STARTER = "def reverse(head):"


# ---------- helpers ----------

def set_now(monkeypatch, moment):
    monkeypatch.setattr("app.services.clock.now", lambda: moment)


def run_sql(app, sql, params=()):
    with app.app_context():
        db = get_db()
        with db.transaction():
            db.execute(sql, params)


def count_sessions(app, exam_id):
    with app.app_context():
        return get_db().fetch_one(
            "SELECT COUNT(*) AS n FROM exam_sessions WHERE exam_id = %s", (exam_id,))["n"]


def iso(moment):
    return moment.isoformat()


@pytest.fixture
def world(app, user_id, make_user):
    """A published 60-minute exam (09:00-12:00) with two questions, assigned to class A,
    which has STUDENT in it. outsider is a student in an unassigned class."""
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    outsider = make_user("student")
    with app.app_context():
        exam = Exam.create(teacher, "Midterm", DURATION, opens_at=OPENS, closes_at=CLOSES,
                           status="published")
        Question.create(exam.id, teacher, "Reverse", SECRET_STATEMENT, SECRET_STARTER, points=10)
        Question.create(exam.id, teacher, "Sum", "Add two numbers", "", points=15)
        class_a = SchoolClass.create("CS200", "A", teacher)
        class_b = SchoolClass.create("CS200", "B", teacher)
        class_a.add_student(student)
        class_b.add_student(outsider)
        db = get_db()
        with db.transaction():
            db.execute("INSERT INTO exam_classes (exam_id, class_id) VALUES (%s, %s)",
                       (exam.id, class_a.id))
    return {"exam": exam.id, "student": student, "outsider": outsider, "teacher": teacher,
            "class_a": class_a.id}


def login_outsider(client, app, world):
    """Log in as the outsider student (made by make_user with a known password)."""
    with app.app_context():
        email = get_db().fetch_one("SELECT email FROM users WHERE id = %s",
                                   (world["outsider"],))["email"]
    client.post("/login", data={"email": email, "password": "extra-pass-1"})


# ---------- compute_deadline (pure) ----------

START = datetime(2026, 12, 10, 9, 30)


def test_deadline_is_start_plus_duration():
    assert compute_deadline(START, 60) == START + timedelta(minutes=60)


def test_deadline_is_capped_at_close_time():
    closes = START + timedelta(minutes=30)
    assert compute_deadline(START, 60, closes_at=closes) == closes


def test_deadline_with_multiplier():
    assert compute_deadline(START, 60, multiplier=1.5) == START + timedelta(minutes=90)


def test_deadline_with_extra_minutes():
    assert compute_deadline(START, 60, extra_minutes=10) == START + timedelta(minutes=70)


def test_deadline_with_decimal_multiplier_from_the_database():
    from decimal import Decimal
    assert compute_deadline(START, 60, Decimal("1.25"), 0) == START + timedelta(minutes=75)


# ---------- GET /api/student/exams ----------

@pytest.mark.parametrize("moment, state", [
    (OPENS - timedelta(minutes=1), "upcoming"),
    (OPENS, "open"),
    (CLOSES - timedelta(seconds=1), "open"),
    (CLOSES, "closed"),
])
def test_my_exams_lists_the_exam_with_its_state(client, login, world, monkeypatch, moment, state):
    set_now(monkeypatch, moment)
    login(STUDENT)
    response = client.get("/api/student/exams")
    assert response.status_code == 200
    [item] = response.get_json()
    assert item == {
        "id": world["exam"], "title": "Midterm", "duration_minutes": DURATION,
        "opens_at": iso(OPENS), "closes_at": iso(CLOSES), "question_count": 2,
        "total_points": 25.0, "state": state, "session_id": None,
        "classes": [{"id": world["class_a"], "name": "CS200", "section": "A"}],
    }


def test_my_exams_shows_in_progress_and_submitted(app, client, login, world, monkeypatch):
    set_now(monkeypatch, OPENS + timedelta(minutes=5))
    login(STUDENT)
    session_id = client.post(f"/api/exams/{world['exam']}/start").get_json()["session_id"]
    [item] = client.get("/api/student/exams").get_json()
    assert item["state"] == "in_progress"
    assert item["session_id"] == session_id

    run_sql(app, "UPDATE exam_sessions SET status = 'submitted' WHERE id = %s", (session_id,))
    set_now(monkeypatch, CLOSES + timedelta(hours=1))   # submitted beats closed
    [item] = client.get("/api/student/exams").get_json()
    assert item["state"] == "submitted"


def test_my_exams_creates_no_session(app, client, login, world, monkeypatch):
    set_now(monkeypatch, OPENS + timedelta(minutes=5))
    login(STUDENT)
    client.get("/api/student/exams")
    assert count_sessions(app, world["exam"]) == 0


def test_student_outside_the_class_does_not_see_the_exam(app, client, world):
    login_outsider(client, app, world)
    response = client.get("/api/student/exams")
    assert response.status_code == 200
    assert response.get_json() == []


@pytest.mark.parametrize("status", ["draft", "closed", "archived"])
def test_unpublished_exams_are_not_listed(app, client, login, world, status):
    run_sql(app, "UPDATE exams SET status = %s WHERE id = %s", (status, world["exam"]))
    login(STUDENT)
    assert client.get("/api/student/exams").get_json() == []


def test_exam_in_two_of_my_classes_is_listed_once(app, client, login, world):
    with app.app_context():
        class_c = SchoolClass.create("CS201", "C", world["teacher"])
        class_c.add_student(world["student"])
    run_sql(app, "INSERT INTO exam_classes (exam_id, class_id) VALUES (%s, %s)",
            (world["exam"], class_c.id))
    login(STUDENT)
    assert len(client.get("/api/student/exams").get_json()) == 1


# ---------- GET /api/exams/<id>/instructions ----------

def test_instructions_show_the_rules_and_no_question_content(app, client, login, world,
                                                             monkeypatch):
    set_now(monkeypatch, OPENS + timedelta(minutes=5))
    login(STUDENT)
    response = client.get(f"/api/exams/{world['exam']}/instructions")
    assert response.status_code == 200
    body = response.get_json()
    assert body == {
        "title": "Midterm", "duration_minutes": DURATION, "question_count": 2,
        "total_points": 25.0, "opens_at": iso(OPENS), "closes_at": iso(CLOSES),
        "instructions": "",
        "monitored": ["tab switches", "full-screen exits", "paste attempts"],
        "state": "open",
    }
    text = response.get_data(as_text=True)
    assert SECRET_STATEMENT not in text
    assert SECRET_STARTER not in text
    assert count_sessions(app, world["exam"]) == 0


def test_instructions_can_be_read_before_the_exam_opens(app, client, login, world, monkeypatch):
    set_now(monkeypatch, OPENS - timedelta(days=1))
    login(STUDENT)
    response = client.get(f"/api/exams/{world['exam']}/instructions")
    assert response.status_code == 200
    assert response.get_json()["state"] == "upcoming"
    assert count_sessions(app, world["exam"]) == 0


# ---------- POST /api/exams/<id>/start ----------

def test_start_creates_a_session_with_a_server_deadline(app, client, login, world, monkeypatch):
    now = OPENS + timedelta(minutes=10)
    set_now(monkeypatch, now)
    login(STUDENT)
    response = client.post(f"/api/exams/{world['exam']}/start")
    assert response.status_code == 201
    body = response.get_json()
    assert body["session_id"]
    assert body["started_at"] == iso(now)
    assert body["deadline_at"] == iso(now + timedelta(minutes=DURATION))
    assert body["server_now"] == iso(now)
    assert body["seconds_left"] == DURATION * 60
    assert count_sessions(app, world["exam"]) == 1


def test_starting_again_returns_the_same_session_without_new_time(app, client, login, world,
                                                                  monkeypatch):
    """US-17: reopening the exam resumes the active session instead of refusing it."""
    first_now = OPENS + timedelta(minutes=10)
    set_now(monkeypatch, first_now)
    login(STUDENT)
    first = client.post(f"/api/exams/{world['exam']}/start")
    assert first.status_code == 201
    started = first.get_json()

    later = first_now + timedelta(minutes=20)
    set_now(monkeypatch, later)
    response = client.post(f"/api/exams/{world['exam']}/start")
    assert response.status_code == 200
    body = response.get_json()
    assert body["session_id"] == started["session_id"]
    assert body["started_at"] == started["started_at"]
    assert body["deadline_at"] == started["deadline_at"]
    assert body["server_now"] == iso(later)
    assert body["seconds_left"] == started["seconds_left"] - 20 * 60
    assert count_sessions(app, world["exam"]) == 1

    # Resuming never moves the deadline.
    with app.app_context():
        row = get_db().fetch_one("SELECT * FROM exam_sessions WHERE id = %s",
                                 (started["session_id"],))
    assert row["deadline_at"] == first_now + timedelta(minutes=DURATION)


def test_resuming_after_the_deadline_is_409_time_over(app, client, login, world, monkeypatch):
    now = OPENS + timedelta(minutes=10)
    set_now(monkeypatch, now)
    login(STUDENT)
    session_id = client.post(f"/api/exams/{world['exam']}/start").get_json()["session_id"]

    set_now(monkeypatch, now + timedelta(minutes=DURATION))   # deadline reached, exam still open
    response = client.post(f"/api/exams/{world['exam']}/start")
    assert response.status_code == 409
    assert response.get_json()["message"] == "Your time for this exam has ended."
    assert count_sessions(app, world["exam"]) == 1
    with app.app_context():
        row = get_db().fetch_one("SELECT * FROM exam_sessions WHERE id = %s", (session_id,))
    assert row["deadline_at"] == now + timedelta(minutes=DURATION)


def test_resuming_an_expired_session_is_409_time_over(app, client, login, world, monkeypatch):
    now = OPENS + timedelta(minutes=10)
    set_now(monkeypatch, now)
    login(STUDENT)
    session_id = client.post(f"/api/exams/{world['exam']}/start").get_json()["session_id"]
    run_sql(app, "UPDATE exam_sessions SET status = 'expired' WHERE id = %s", (session_id,))

    set_now(monkeypatch, now + timedelta(minutes=5))   # still before the deadline
    response = client.post(f"/api/exams/{world['exam']}/start")
    assert response.status_code == 409
    assert response.get_json()["message"] == "Your time for this exam has ended."
    assert count_sessions(app, world["exam"]) == 1


def test_starting_30_minutes_before_close_is_capped_at_close(client, login, world, monkeypatch):
    set_now(monkeypatch, CLOSES - timedelta(minutes=30))
    login(STUDENT)
    body = client.post(f"/api/exams/{world['exam']}/start").get_json()
    assert body["deadline_at"] == iso(CLOSES)
    assert body["seconds_left"] == 30 * 60


def test_start_before_opens_at_is_409(app, client, login, world, monkeypatch):
    set_now(monkeypatch, OPENS - timedelta(seconds=1))
    login(STUDENT)
    response = client.post(f"/api/exams/{world['exam']}/start")
    assert response.status_code == 409
    assert response.get_json()["message"] == "This exam hasn't opened yet."
    assert count_sessions(app, world["exam"]) == 0


@pytest.mark.parametrize("moment", [CLOSES, CLOSES + timedelta(hours=1)])
def test_start_at_or_after_closes_at_is_409(app, client, login, world, monkeypatch, moment):
    set_now(monkeypatch, moment)
    login(STUDENT)
    response = client.post(f"/api/exams/{world['exam']}/start")
    assert response.status_code == 409
    assert response.get_json()["message"] == "This exam has closed."
    assert count_sessions(app, world["exam"]) == 0


def test_start_after_submitting_is_409(app, client, login, world, monkeypatch):
    set_now(monkeypatch, OPENS + timedelta(minutes=10))
    login(STUDENT)
    session_id = client.post(f"/api/exams/{world['exam']}/start").get_json()["session_id"]
    run_sql(app, "UPDATE exam_sessions SET status = 'submitted' WHERE id = %s", (session_id,))
    response = client.post(f"/api/exams/{world['exam']}/start")
    assert response.status_code == 409
    assert response.get_json()["message"] == "You've already submitted this exam."


# ---------- one exam at a time ----------

def add_second_exam(app, world, title="Quiz"):
    """Another published exam, open at the same time, assigned to both classes."""
    with app.app_context():
        db = get_db()
        class_ids = [row["id"] for row in db.fetch_all("SELECT id FROM classes")]
        exam = Exam.create(world["teacher"], title, 30, opens_at=OPENS, closes_at=CLOSES,
                           status="published")
        with db.transaction():
            for class_id in class_ids:
                db.execute("INSERT INTO exam_classes (exam_id, class_id) VALUES (%s, %s)",
                           (exam.id, class_id))
    return exam.id


def test_a_second_exam_is_refused_while_another_is_in_progress(app, client, login, world,
                                                               monkeypatch):
    set_now(monkeypatch, OPENS + timedelta(minutes=10))
    login(STUDENT)
    assert client.post(f"/api/exams/{world['exam']}/start").status_code == 201
    second = add_second_exam(app, world)

    response = client.post(f"/api/exams/{second}/start")
    assert response.status_code == 409
    assert response.get_json()["message"] == \
        "You already have an exam in progress. Finish it before starting another."
    assert count_sessions(app, second) == 0


def test_a_second_exam_is_allowed_after_the_first_is_submitted(app, client, login, world,
                                                               monkeypatch):
    set_now(monkeypatch, OPENS + timedelta(minutes=10))
    login(STUDENT)
    session_id = client.post(f"/api/exams/{world['exam']}/start").get_json()["session_id"]
    run_sql(app, "UPDATE exam_sessions SET status = 'submitted' WHERE id = %s", (session_id,))
    second = add_second_exam(app, world)

    assert client.post(f"/api/exams/{second}/start").status_code == 201
    assert count_sessions(app, second) == 1


def test_a_second_exam_is_allowed_after_the_first_deadline(app, client, login, world,
                                                           monkeypatch):
    set_now(monkeypatch, OPENS + timedelta(minutes=10))
    login(STUDENT)
    assert client.post(f"/api/exams/{world['exam']}/start").status_code == 201
    second = add_second_exam(app, world)

    set_now(monkeypatch, OPENS + timedelta(minutes=10 + DURATION, seconds=1))
    assert client.post(f"/api/exams/{second}/start").status_code == 201


def test_another_student_is_not_blocked_by_someone_elses_session(app, client, login, world,
                                                                 monkeypatch):
    set_now(monkeypatch, OPENS + timedelta(minutes=10))
    login(STUDENT)
    assert client.post(f"/api/exams/{world['exam']}/start").status_code == 201
    second = add_second_exam(app, world)

    login_outsider(client, app, world)
    assert client.post(f"/api/exams/{second}/start").status_code == 201

    assert count_sessions(app, world["exam"]) == 1


def test_times_in_the_request_body_are_ignored(app, client, login, world, monkeypatch):
    now = OPENS + timedelta(minutes=10)
    set_now(monkeypatch, now)
    login(STUDENT)
    response = client.post(f"/api/exams/{world['exam']}/start", json={
        "started_at": "2000-01-01T00:00:00",
        "deadline_at": "2099-01-01T00:00:00",
        "duration_minutes": 9999,
        "now": "2000-01-01T00:00:00",
    })
    assert response.status_code == 201
    body = response.get_json()
    assert body["started_at"] == iso(now)
    assert body["deadline_at"] == iso(now + timedelta(minutes=DURATION))
    with app.app_context():
        row = get_db().fetch_one("SELECT * FROM exam_sessions WHERE id = %s",
                                 (body["session_id"],))
    assert row["started_at"] == now
    assert row["deadline_at"] == now + timedelta(minutes=DURATION)


def test_two_tabs_starting_at_once_resume_the_same_session(app, client, login, world,
                                                           monkeypatch):
    """Simulate the race: the first lookup misses (the other tab hasn't inserted yet), then
    the INSERT hits the unique key. The second tab gets the winner's session back (US-17)
    and no second row appears."""
    now = OPENS + timedelta(minutes=10)
    set_now(monkeypatch, now)
    winner_deadline = now + timedelta(minutes=DURATION)
    run_sql(app, "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at)"
                 " VALUES (%s, %s, %s, %s)", (world["exam"], world["student"], now, winner_deadline))
    with app.app_context():
        winner_id = get_db().fetch_one(
            "SELECT id FROM exam_sessions WHERE exam_id = %s AND student_id = %s",
            (world["exam"], world["student"]))["id"]

    real_find_for = ExamSession.find_for.__func__
    calls = {"n": 0}

    def first_call_misses(cls, exam_id, student_id):
        calls["n"] += 1
        return None if calls["n"] == 1 else real_find_for(cls, exam_id, student_id)

    monkeypatch.setattr(ExamSession, "find_for", classmethod(first_call_misses))
    login(STUDENT)
    later = now + timedelta(minutes=1)
    set_now(monkeypatch, later)
    response = client.post(f"/api/exams/{world['exam']}/start")
    assert response.status_code == 200
    body = response.get_json()
    assert body["session_id"] == winner_id
    assert body["started_at"] == iso(now)
    assert body["deadline_at"] == iso(winner_deadline)
    assert body["seconds_left"] == DURATION * 60 - 60
    assert calls["n"] == 2
    assert count_sessions(app, world["exam"]) == 1


# ---------- GET /api/sessions/<id> ----------

def test_get_my_session(client, login, world, monkeypatch):
    set_now(monkeypatch, OPENS + timedelta(minutes=10))
    login(STUDENT)
    started = client.post(f"/api/exams/{world['exam']}/start").get_json()

    later = OPENS + timedelta(minutes=25)
    set_now(monkeypatch, later)
    response = client.get(f"/api/sessions/{started['session_id']}")
    assert response.status_code == 200
    body = response.get_json()
    assert body["id"] == started["session_id"]
    assert body["exam_id"] == world["exam"]
    assert body["started_at"] == started["started_at"]
    assert body["deadline_at"] == started["deadline_at"]
    assert body["status"] == "active"
    assert body["server_now"] == iso(later)
    assert body["seconds_left"] == 45 * 60


def test_seconds_left_is_never_negative(client, login, world, monkeypatch):
    set_now(monkeypatch, OPENS + timedelta(minutes=10))
    login(STUDENT)
    session_id = client.post(f"/api/exams/{world['exam']}/start").get_json()["session_id"]
    set_now(monkeypatch, CLOSES + timedelta(hours=5))
    assert client.get(f"/api/sessions/{session_id}").get_json()["seconds_left"] == 0


def test_another_students_session_is_403(app, client, login, world, monkeypatch):
    set_now(monkeypatch, OPENS + timedelta(minutes=10))
    login(STUDENT)
    session_id = client.post(f"/api/exams/{world['exam']}/start").get_json()["session_id"]
    client.post("/logout")
    login_outsider(client, app, world)
    assert client.get(f"/api/sessions/{session_id}").status_code == 403


def test_missing_session_is_404(client, login, world):
    login(STUDENT)
    assert client.get("/api/sessions/99999").status_code == 404


# ---------- refusals ----------

STUDENT_URLS = [
    ("get", "/api/student/exams"),
    ("get", "/api/exams/{exam}/instructions"),
    ("post", "/api/exams/{exam}/start"),
    ("get", "/api/sessions/1"),
]


@pytest.mark.parametrize("method, url", STUDENT_URLS)
def test_visitor_gets_401(client, world, method, url):
    response = getattr(client, method)(url.format(exam=world["exam"]))
    assert response.status_code == 401


@pytest.mark.parametrize("person", [TEACHER, ADMIN])
@pytest.mark.parametrize("method, url", STUDENT_URLS)
def test_teachers_and_admins_get_403(app, client, login, world, monkeypatch, person, method, url):
    set_now(monkeypatch, OPENS + timedelta(minutes=10))
    login(person)
    response = getattr(client, method)(url.format(exam=world["exam"]))
    assert response.status_code == 403
    assert count_sessions(app, world["exam"]) == 0


@pytest.mark.parametrize("method, url", STUDENT_URLS[1:3])
def test_student_outside_the_class_gets_403(app, client, world, monkeypatch, method, url):
    set_now(monkeypatch, OPENS + timedelta(minutes=10))
    login_outsider(client, app, world)
    response = getattr(client, method)(url.format(exam=world["exam"]))
    assert response.status_code == 403
    assert count_sessions(app, world["exam"]) == 0


@pytest.mark.parametrize("method, url", STUDENT_URLS[1:3])
def test_draft_exam_is_404(app, client, login, world, monkeypatch, method, url):
    run_sql(app, "UPDATE exams SET status = 'draft' WHERE id = %s", (world["exam"],))
    set_now(monkeypatch, OPENS + timedelta(minutes=10))
    login(STUDENT)
    assert getattr(client, method)(url.format(exam=world["exam"])).status_code == 404
    assert count_sessions(app, world["exam"]) == 0


@pytest.mark.parametrize("method, url", STUDENT_URLS[1:3])
def test_missing_exam_is_404(client, login, world, method, url):
    login(STUDENT)
    assert getattr(client, method)(url.format(exam=99999)).status_code == 404


# ---------- the bare instructions page ----------

def test_instructions_page_escapes_the_title(app, client, login, world, monkeypatch):
    run_sql(app, "UPDATE exams SET title = %s WHERE id = %s",
            ("<script>alert(1)</script>", world["exam"]))
    set_now(monkeypatch, OPENS + timedelta(minutes=10))
    login(STUDENT)
    response = client.get(f"/student/exams/{world['exam']}/instructions")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "tab switches" in html
    assert SECRET_STATEMENT not in html
    assert count_sessions(app, world["exam"]) == 0


def test_instructions_page_refuses_an_outsider(app, client, world):
    login_outsider(client, app, world)
    assert client.get(f"/student/exams/{world['exam']}/instructions").status_code == 403


def test_instructions_page_needs_the_ticked_confirmation(app, client, login, world, monkeypatch):
    set_now(monkeypatch, OPENS + timedelta(minutes=10))
    login(STUDENT)
    html = client.get(f"/student/exams/{world['exam']}/instructions").get_data(as_text=True)
    assert 'id="confirm-start"' in html
    assert 'id="start-exam"' in html
    assert "disabled" in html
    assert count_sessions(app, world["exam"]) == 0


def test_instructions_page_offers_no_start_before_the_exam_opens(
        client, login, world, monkeypatch):
    set_now(monkeypatch, OPENS - timedelta(days=1))
    login(STUDENT)
    html = client.get(f"/student/exams/{world['exam']}/instructions").get_data(as_text=True)
    assert 'id="start-exam"' not in html
    assert "has not opened yet" in html


def test_instructions_page_offers_no_start_after_the_exam_closed(
        client, login, world, monkeypatch):
    set_now(monkeypatch, CLOSES + timedelta(minutes=1))
    login(STUDENT)
    html = client.get(f"/student/exams/{world['exam']}/instructions").get_data(as_text=True)
    assert 'id="start-exam"' not in html
    assert "closed" in html.lower()


def test_instructions_page_says_resume_for_an_active_session(
        app, client, login, world, monkeypatch):
    set_now(monkeypatch, OPENS + timedelta(minutes=10))
    login(STUDENT)
    session_id = client.post(f"/api/exams/{world['exam']}/start").get_json()["session_id"]
    html = client.get(f"/student/exams/{world['exam']}/instructions").get_data(as_text=True)
    assert "Resume exam" in html
    assert f"/student/sessions/{session_id}/workspace" in html
    assert 'id="start-exam"' not in html
    assert count_sessions(app, world["exam"]) == 1


# ---------- /api/student/overview: upcoming exams ----------

def upcoming_codes(client, login):
    login(STUDENT)
    return [item["code"] for item in client.get("/api/student/overview").get_json()["upcomingExams"]]


def test_dashboard_lists_a_published_exam_from_my_class(client, login, world, monkeypatch):
    set_now(monkeypatch, OPENS + timedelta(minutes=5))
    login(STUDENT)
    data = client.get("/api/student/overview").get_json()
    assert data["upcomingExams"] == [{"code": "Midterm", "label": "open now"}]
    assert data["courses"] == [{"code": "CS200 – A", "teacher": TEACHER["name"]}]
    assert data["practice"] == {"solved": 0, "total": 0}


def test_dashboard_hides_draft_closed_expired_and_other_class_exams(
        app, client, login, world, monkeypatch):
    teacher = world["teacher"]
    with app.app_context():
        Exam.create(teacher, "Draft", DURATION, opens_at=OPENS, closes_at=CLOSES)
        Exam.create(teacher, "Cancelled", DURATION, opens_at=OPENS, closes_at=CLOSES,
                    status="closed")
        expired = Exam.create(teacher, "Expired", DURATION,
                              opens_at=OPENS - timedelta(days=2),
                              closes_at=OPENS - timedelta(days=1), status="published")
        foreign = Exam.create(teacher, "Foreign", DURATION, opens_at=OPENS,
                              closes_at=CLOSES, status="published")
        class_b = SchoolClass.create("CS200", "Z", teacher)
        db = get_db()
        class_a_id = SchoolClass.find_by_name_section("CS200", "A").id
        with db.transaction():
            db.execute("INSERT INTO exam_classes (exam_id, class_id) VALUES (%s, %s)",
                       (expired.id, class_a_id))
            db.execute("INSERT INTO exam_classes (exam_id, class_id) VALUES (%s, %s)",
                       (foreign.id, class_b.id))
    set_now(monkeypatch, OPENS + timedelta(minutes=5))
    assert upcoming_codes(client, login) == ["Midterm"]


def test_dashboard_drops_a_submitted_exam(app, client, login, world, monkeypatch):
    set_now(monkeypatch, OPENS + timedelta(minutes=5))
    login(STUDENT)
    assert client.post(f"/api/exams/{world['exam']}/start").status_code == 201
    assert upcoming_codes(client, login) == ["Midterm"]
    run_sql(app, "UPDATE exam_sessions SET status = 'submitted' WHERE exam_id = %s",
            (world["exam"],))
    assert upcoming_codes(client, login) == []


@pytest.mark.parametrize("moment, label", [
    (OPENS - timedelta(hours=2), "today"),
    (OPENS - timedelta(days=1), "tomorrow"),
    (OPENS - timedelta(days=3), OPENS.strftime("%a")),
])
def test_dashboard_labels_the_open_day(client, login, world, monkeypatch, moment, label):
    set_now(monkeypatch, moment)
    login(STUDENT)
    [item] = client.get("/api/student/overview").get_json()["upcomingExams"]
    assert item["label"] == label

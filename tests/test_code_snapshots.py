"""US-16: auto-save. Each save is a new snapshot, the latest one is restored, and nothing
is written once the server clock has reached the deadline."""
from datetime import datetime, timedelta

import pytest

from app.database import get_db
from app.models.code_snapshot import CodeSnapshot
from app.models.exam import Exam
from app.models.question import Question
from app.models.school_class import SchoolClass
from tests.conftest import ADMIN, STUDENT, TEACHER

OPENS = datetime(2026, 12, 10, 9, 0)
CLOSES = datetime(2026, 12, 10, 12, 0)
STARTED = OPENS + timedelta(minutes=10)
DEADLINE = STARTED + timedelta(minutes=60)
NOW = STARTED + timedelta(minutes=5)


def set_now(monkeypatch, moment):
    monkeypatch.setattr("app.services.clock.now", lambda: moment)


def run_sql(app, sql, params=()):
    with app.app_context():
        db = get_db()
        with db.transaction():
            return db.execute(sql, params)


def add_session(app, exam_id, student_id, status="active"):
    return run_sql(app, "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at,"
                        " status) VALUES (%s, %s, %s, %s, %s)",
                   (exam_id, student_id, STARTED, DEADLINE, status))


@pytest.fixture
def world(app, user_id, make_user):
    """A published exam with two questions and an active session for STUDENT."""
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    other_student = make_user("student")
    with app.app_context():
        exam = Exam.create(teacher, "Midterm", 60, opens_at=OPENS, closes_at=CLOSES,
                           status="published")
        class_a = SchoolClass.create("CS200", "A", teacher)
        class_a.add_student(student)
        class_a.add_student(other_student)
        db = get_db()
        with db.transaction():
            db.execute("INSERT INTO exam_classes (exam_id, class_id) VALUES (%s, %s)",
                       (exam.id, class_a.id))
        first = Question.create(exam.id, teacher, "First", "S1", position=1, points=10)
        second = Question.create(exam.id, teacher, "Second", "S2", position=2, points=5)
    session = add_session(app, exam.id, student)
    return {"exam": exam.id, "teacher": teacher, "student": student,
            "other_student": other_student, "session": session,
            "first": first.id, "second": second.id}


def detail_url(world, question_id):
    return f"/api/sessions/{world['session']}/questions/{question_id}"


def save_url(world, question_id):
    return f"/api/sessions/{world['session']}/questions/{question_id}/code"


def snapshot_rows(app):
    with app.app_context():
        return list(get_db().fetch_all("SELECT * FROM code_snapshots ORDER BY id"))


def login_other_student(client, app, world):
    with app.app_context():
        email = get_db().fetch_one("SELECT email FROM users WHERE id = %s",
                                   (world["other_student"],))["email"]
    client.post("/login", data={"email": email, "password": "extra-pass-1"})


# ---------- saving ----------

def test_save_creates_a_snapshot_stamped_by_the_server_clock(client, login, world, app,
                                                             monkeypatch):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    response = client.put(save_url(world, world["first"]), json={"code": "print(1)\n"})
    assert response.status_code == 201
    body = response.get_json()
    assert body["question_id"] == world["first"]
    assert body["saved_at"] == NOW.isoformat()

    rows = snapshot_rows(app)
    assert len(rows) == 1
    assert rows[0]["session_id"] == world["session"]
    assert rows[0]["question_id"] == world["first"]
    assert rows[0]["code"] == "print(1)\n"
    assert rows[0]["saved_at"] == NOW


def test_each_save_is_a_new_snapshot_not_an_overwrite(client, login, world, app, monkeypatch):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    client.put(save_url(world, world["first"]), json={"code": "v1"})
    later = NOW + timedelta(seconds=5)
    set_now(monkeypatch, later)
    second = client.put(save_url(world, world["first"]), json={"code": "v2"})
    assert second.status_code == 201
    assert second.get_json()["saved_at"] == later.isoformat()

    rows = snapshot_rows(app)
    assert [row["code"] for row in rows] == ["v1", "v2"]


def test_snapshots_are_kept_per_question(client, login, world, app, monkeypatch):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    client.put(save_url(world, world["first"]), json={"code": "one"})
    client.put(save_url(world, world["second"]), json={"code": "two"})

    with app.app_context():
        assert CodeSnapshot.latest_for(world["session"], world["first"]).code == "one"
        assert CodeSnapshot.latest_for(world["session"], world["second"]).code == "two"


# ---------- restoring ----------

def test_detail_has_nothing_saved_before_the_first_save(client, login, world, monkeypatch):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    body = client.get(detail_url(world, world["first"])).get_json()
    assert body["saved_code"] is None
    assert body["saved_at"] is None


def test_detail_returns_the_latest_saved_code(client, login, world, monkeypatch):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    client.put(save_url(world, world["first"]), json={"code": "older"})
    later = NOW + timedelta(seconds=5)
    set_now(monkeypatch, later)
    client.put(save_url(world, world["first"]), json={"code": "latest"})

    body = client.get(detail_url(world, world["first"])).get_json()
    assert body["saved_code"] == "latest"
    assert body["saved_at"] == later.isoformat()


def test_detail_restores_the_submitted_answer_over_an_older_draft(
        app, client, login, world, monkeypatch):
    """After US-18 submit, reloading must show the submitted code, not a stale draft."""
    from app.models.submission import Submission

    set_now(monkeypatch, NOW)
    login(STUDENT)
    client.put(save_url(world, world["first"]), json={"code": "draft"})
    with app.app_context():
        Submission.create(world["session"], world["first"], "final answer", NOW)

    body = client.get(detail_url(world, world["first"])).get_json()
    assert body["saved_code"] == "final answer"
    assert body["saved_at"] == NOW.isoformat()


def test_a_saved_question_is_in_progress_in_the_sidebar_list(client, login, world,
                                                             monkeypatch):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    client.put(save_url(world, world["first"]), json={"code": "x"})
    listing = client.get(f"/api/sessions/{world['session']}/questions").get_json()
    assert [item["status"] for item in listing] == ["in_progress", "not_started"]


# ---------- the deadline ----------

@pytest.mark.parametrize("moment", [DEADLINE, DEADLINE + timedelta(minutes=1)])
def test_a_save_at_or_after_the_deadline_is_refused_and_writes_nothing(
        client, login, world, app, monkeypatch, moment):
    set_now(monkeypatch, moment)
    login(STUDENT)
    response = client.put(save_url(world, world["first"]), json={"code": "late"})
    assert response.status_code == 409
    assert response.get_json()["message"] == "Time is up."
    assert snapshot_rows(app) == []


def test_a_save_one_second_before_the_deadline_is_accepted(client, login, world, app,
                                                           monkeypatch):
    set_now(monkeypatch, DEADLINE - timedelta(seconds=1))
    login(STUDENT)
    assert client.put(save_url(world, world["first"]), json={"code": "just in time"}) \
        .status_code == 201
    assert len(snapshot_rows(app)) == 1


def test_a_submitted_session_is_refused(client, login, world, app, monkeypatch):
    run_sql(app, "UPDATE exam_sessions SET status = 'submitted' WHERE id = %s",
            (world["session"],))
    set_now(monkeypatch, NOW)
    login(STUDENT)
    response = client.put(save_url(world, world["first"]), json={"code": "x"})
    assert response.status_code == 409
    assert response.get_json()["message"] == "This exam session has ended."
    assert snapshot_rows(app) == []


# ---------- ownership and validation ----------

def test_another_students_session_is_403_and_writes_nothing(app, client, world, monkeypatch):
    set_now(monkeypatch, NOW)
    login_other_student(client, app, world)
    response = client.put(save_url(world, world["first"]), json={"code": "x"})
    assert response.status_code == 403
    assert snapshot_rows(app) == []


def test_missing_session_is_404(client, login, world, monkeypatch):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    url = f"/api/sessions/99999/questions/{world['first']}/code"
    assert client.put(url, json={"code": "x"}).status_code == 404


def test_a_question_from_another_exam_is_404_and_writes_nothing(app, client, login, world,
                                                                monkeypatch):
    with app.app_context():
        other_exam = Exam.create(world["teacher"], "Other", 30, opens_at=OPENS,
                                 closes_at=CLOSES, status="published")
        foreign = Question.create(other_exam.id, world["teacher"], "Foreign", "Secret S")
    set_now(monkeypatch, NOW)
    login(STUDENT)
    response = client.put(save_url(world, foreign.id), json={"code": "x"})
    assert response.status_code == 404
    assert snapshot_rows(app) == []


@pytest.mark.parametrize("payload", [{}, {"code": ""}, {"code": "   "}, {"code": 42},
                                     {"code": None}])
def test_code_is_required_and_must_be_text(client, login, world, app, monkeypatch, payload):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    response = client.put(save_url(world, world["first"]), json=payload)
    assert response.status_code == 400
    assert "code" in response.get_json()["fields"]
    assert snapshot_rows(app) == []


def test_a_non_json_body_is_a_validation_error(client, login, world, app, monkeypatch):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    response = client.put(save_url(world, world["first"]), data="not json",
                          content_type="text/plain")
    assert response.status_code == 400
    assert snapshot_rows(app) == []


def test_absurdly_long_code_is_refused(client, login, world, app, monkeypatch):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    response = client.put(save_url(world, world["first"]), json={"code": "x" * 100_001})
    assert response.status_code == 400
    assert snapshot_rows(app) == []


@pytest.mark.parametrize("person", [TEACHER, ADMIN])
def test_teachers_and_admins_get_403(client, login, world, person, monkeypatch):
    set_now(monkeypatch, NOW)
    login(person)
    assert client.put(save_url(world, world["first"]), json={"code": "x"}).status_code == 403


def test_visitors_get_401(client, world):
    assert client.put(save_url(world, world["first"]), json={"code": "x"}).status_code == 401


def test_get_is_not_allowed_on_the_save_endpoint(client, login, world, monkeypatch):
    set_now(monkeypatch, NOW)
    login(STUDENT)
    assert client.get(save_url(world, world["first"])).status_code == 405

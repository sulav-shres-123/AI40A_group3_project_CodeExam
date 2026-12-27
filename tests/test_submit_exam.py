"""US-18: submitting the whole exam saves every answer and ends the session.

The server sets submitted_at and decides that the session is over; the request only
carries code.
"""
from datetime import datetime, timedelta

import pytest

from app.database import get_db
from app.models.exam import Exam
from app.models.exam_session import ExamSession
from app.models.question import Question
from app.models.school_class import SchoolClass
from app.services.sessions import question_status
from tests.conftest import ADMIN, STUDENT, TEACHER

OPENS = datetime(2026, 12, 10, 9, 0)
CLOSES = datetime(2026, 12, 10, 12, 0)
STARTED = OPENS + timedelta(minutes=10)
DEADLINE = STARTED + timedelta(minutes=60)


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


def submissions_for(app, session_id):
    with app.app_context():
        return list(get_db().fetch_all(
            "SELECT * FROM submissions WHERE session_id = %s ORDER BY id", (session_id,)))


def session_row(app, session_id):
    with app.app_context():
        return get_db().fetch_one("SELECT * FROM exam_sessions WHERE id = %s", (session_id,))


@pytest.fixture
def world(app, user_id, make_user):
    """A published exam with two questions, an active session for STUDENT, and another
    student who has no session."""
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    other_student = make_user("student")
    with app.app_context():
        exam = Exam.create(teacher, "Midterm", 60, opens_at=OPENS, closes_at=CLOSES,
                           status="published")
        first = Question.create(exam.id, teacher, "First", "S1", "def f():", position=1)
        second = Question.create(exam.id, teacher, "Second", "S2", "def g():", position=2)
        class_a = SchoolClass.create("CS200", "A", teacher)
        class_a.add_student(student)
        class_a.add_student(other_student)
        db = get_db()
        with db.transaction():
            db.execute("INSERT INTO exam_classes (exam_id, class_id) VALUES (%s, %s)",
                       (exam.id, class_a.id))
    session = add_session(app, exam.id, student)
    return {"exam": exam.id, "teacher": teacher, "student": student,
            "other_student": other_student, "first": first.id, "second": second.id,
            "session": session}


def submit_url(world):
    return f"/api/sessions/{world['session']}/submit"


def login_other_student(client, app, world):
    with app.app_context():
        email = get_db().fetch_one("SELECT email FROM users WHERE id = %s",
                                   (world["other_student"],))["email"]
    client.post("/login", data={"email": email, "password": "extra-pass-1"})


def answers(world):
    return {"answers": [
        {"question_id": world["first"], "code": "print('first')"},
        {"question_id": world["second"], "code": "print('second')"},
    ]}


def save_every_answer(client, world):
    """Submit each question on its own, as a student working through the exam would."""
    for question_id in (world["first"], world["second"]):
        response = client.post(save_url(world),
                               json={"question_id": question_id, "code": "print('saved')"})
        assert response.status_code == 200


# ---------- the happy path ----------

def test_submit_saves_every_answer_and_ends_the_session(client, login, world, monkeypatch):
    now = STARTED + timedelta(minutes=5)
    set_now(monkeypatch, now)
    login(STUDENT)
    save_every_answer(client, world)

    response = client.post(submit_url(world), json=answers(world))
    assert response.status_code == 200
    body = response.get_json()
    assert body["session_id"] == world["session"]
    assert body["status"] == "submitted"
    assert body["submitted_at"] == now.isoformat()
    assert body["submitted_questions"] == [world["first"], world["second"]]
    assert [(item["question_id"], item["status"]) for item in body["submissions"]] == [
        (world["first"], "queued"), (world["second"], "queued")]
    assert all(isinstance(item["submission_id"], int) for item in body["submissions"])

    session = session_row(client.application, world["session"])
    assert session["status"] == "submitted"
    assert session["submitted_at"] == now

    rows = submissions_for(client.application, world["session"])
    finals = [row for row in rows if row["is_final"] == 1]
    assert [(row["question_id"], row["code"]) for row in finals] == [
        (world["first"], "print('first')"),
        (world["second"], "print('second')"),
    ]
    assert all(row["status"] == "queued" for row in rows)


def test_the_server_sets_the_submission_time(client, login, world, monkeypatch):
    now = STARTED + timedelta(minutes=5)
    set_now(monkeypatch, now)
    login(STUDENT)
    save_every_answer(client, world)
    body = answers(world)
    body["submitted_at"] = "2000-01-01T00:00:00"
    body["status"] = "graded"

    client.post(submit_url(world), json=body)

    assert session_row(client.application, world["session"])["submitted_at"] == now
    assert all(row["status"] == "queued"
               for row in submissions_for(client.application, world["session"]))


def test_the_latest_code_for_a_question_wins(client, login, world, monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    save_every_answer(client, world)
    body = {"answers": [
        {"question_id": world["first"], "code": "first attempt"},
        {"question_id": world["first"], "code": "latest attempt"},
    ]}

    assert client.post(submit_url(world), json=body).status_code == 200

    rows = submissions_for(client.application, world["session"])
    finals = [row for row in rows if row["is_final"] == 1]
    first_final = [row["code"] for row in finals if row["question_id"] == world["first"]]
    assert first_final == ["latest attempt"]


def code_url(world, question):
    return f"/api/sessions/{world['session']}/questions/{world[question]}/code"


def test_ending_the_exam_with_a_question_still_open_submits_it(client, login, world,
                                                               monkeypatch):
    """US-18: Submit Exam submits unsubmitted questions too, then ends the session."""
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    client.post(save_url(world), json={"question_id": world["first"], "code": "print('hi')"})

    response = client.post(submit_url(world), json=answers(world))
    assert response.status_code == 200
    assert session_row(client.application, world["session"])["status"] == "submitted"
    finals = {row["question_id"]: row["code"]
              for row in submissions_for(client.application, world["session"])
              if row["is_final"] == 1}
    assert finals == {world["first"]: "print('first')", world["second"]: "print('second')"}


def test_ending_the_exam_without_code_sent_uses_the_latest_saved_code(client, login, world,
                                                                      monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    assert client.put(code_url(world, "second"), json={"code": "print('autosaved')"}
                      ).status_code == 201

    response = client.post(submit_url(world), json={"answers": []})
    assert response.status_code == 200
    rows = submissions_for(client.application, world["session"])
    assert [(row["question_id"], row["code"], row["auto_submitted"]) for row in rows] == [
        (world["second"], "print('autosaved')", 1)]
    assert session_row(client.application, world["session"])["status"] == "submitted"


def test_ending_the_exam_with_nothing_written_still_ends_it(client, login, world, monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    response = client.post(submit_url(world), json={"answers": []})
    assert response.status_code == 200
    assert session_row(client.application, world["session"])["status"] == "submitted"
    assert submissions_for(client.application, world["session"]) == []


def test_question_status_turns_submitted_after_the_exam_is_submitted(
        client, login, world, monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    save_every_answer(client, world)
    assert client.post(submit_url(world), json=answers(world)).status_code == 200

    with client.application.app_context():
        session = ExamSession.find_by_id(world["session"])
        question = Question.find_by_id(world["first"])
        assert question_status(session, question) == "submitted"


# ---------- refusals ----------

def test_submitting_twice_is_refused(client, login, world, monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    save_every_answer(client, world)
    assert client.post(submit_url(world), json=answers(world)).status_code == 200
    saved_rows = len(submissions_for(client.application, world["session"]))

    response = client.post(submit_url(world), json=answers(world))
    assert response.status_code == 409
    assert response.get_json()["message"] == "This exam session has ended."
    assert len(submissions_for(client.application, world["session"])) == saved_rows


def test_another_students_session_is_403(app, client, world, monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login_other_student(client, app, world)
    response = client.post(submit_url(world), json=answers(world))
    assert response.status_code == 403
    assert session_row(app, world["session"])["status"] == "active"


def test_missing_session_is_404(client, login, world, monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    response = client.post("/api/sessions/99999/submit", json={"answers": []})
    assert response.status_code == 404


@pytest.mark.parametrize("moment", [DEADLINE, DEADLINE + timedelta(minutes=1)])
def test_submitting_at_or_after_the_deadline_is_409(client, login, world, monkeypatch, moment):
    set_now(monkeypatch, moment)
    login(STUDENT)
    response = client.post(submit_url(world), json=answers(world))
    assert response.status_code == 409
    assert response.get_json()["message"] == "Time is up."
    assert session_row(client.application, world["session"])["status"] == "active"


@pytest.mark.parametrize("person", [TEACHER, ADMIN])
def test_teachers_and_admins_get_403(client, login, world, monkeypatch, person):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(person)
    assert client.post(submit_url(world), json=answers(world)).status_code == 403


def test_visitors_get_401(client, world):
    assert client.post(submit_url(world), json=answers(world)).status_code == 401


# ---------- validation: nothing is saved when the body is wrong ----------

@pytest.mark.parametrize("body, message", [
    ({"answers": "not a list"}, "answers must be a list."),
    ({"answers": ["not an object"]}, "Each answer must be an object."),
    ({"answers": [{"question_id": "1", "code": "x"}]},
     "Each answer needs a numeric question_id."),
    ({"answers": [{"question_id": 1}]}, "Each answer needs code as text."),
    ({"answers": [{"question_id": 1, "code": 42}]}, "Each answer needs code as text."),
])
def test_malformed_answers_are_400(client, login, world, monkeypatch, body, message):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    response = client.post(submit_url(world), json=body)
    assert response.status_code == 400
    assert response.get_json()["message"] == message
    assert session_row(client.application, world["session"])["status"] == "active"
    assert submissions_for(client.application, world["session"]) == []


def test_a_question_from_another_exam_is_400(app, client, login, world, monkeypatch):
    with app.app_context():
        other_exam = Exam.create(world["teacher"], "Other", 30, opens_at=OPENS,
                                 closes_at=CLOSES, status="published")
        foreign = Question.create(other_exam.id, world["teacher"], "Foreign", "S")
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)

    response = client.post(submit_url(world), json={
        "answers": [{"question_id": foreign.id, "code": "x"}]})
    assert response.status_code == 400
    assert response.get_json()["message"] == "That question is not part of this exam."
    assert session_row(app, world["session"])["status"] == "active"
    assert submissions_for(app, world["session"]) == []


def test_a_body_that_is_not_an_object_is_400(client, login, world, monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    response = client.post(submit_url(world), json=["not", "an", "object"])
    assert response.status_code == 400
    assert response.get_json()["message"] == "Send a JSON object with an answers list."


# ---------- Submit solution: save one answer, session stays active ----------

def save_url(world):
    return f"/api/sessions/{world['session']}/answers"


def test_saving_one_answer_persists_it_and_keeps_the_session_active(
        client, login, world, monkeypatch):
    now = STARTED + timedelta(minutes=5)
    set_now(monkeypatch, now)
    login(STUDENT)

    response = client.post(save_url(world),
                           json={"question_id": world["first"], "code": "print('hi')"})
    assert response.status_code == 200
    body = response.get_json()
    assert body["session_id"] == world["session"]
    assert body["question_id"] == world["first"]
    assert body["submitted_at"] == now.isoformat()
    assert body["status"] == "queued"

    rows = submissions_for(client.application, world["session"])
    assert body["submission_id"] == rows[0]["id"]
    assert [(row["question_id"], row["code"], row["is_final"]) for row in rows] == [
        (world["first"], "print('hi')", 1)]
    assert all(row["status"] == "queued" for row in rows)


def test_saving_the_same_answer_again_keeps_the_latest_as_final(
        client, login, world, monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)

    client.post(save_url(world), json={"question_id": world["first"], "code": "first"})
    response = client.post(save_url(world),
                           json={"question_id": world["first"], "code": "latest"})
    assert response.status_code == 200

    rows = submissions_for(client.application, world["session"])
    assert [(row["code"], row["is_final"]) for row in rows] == [("first", 0), ("latest", 1)]
    with client.application.app_context():
        session = ExamSession.find_by_id(world["session"])
        question = Question.find_by_id(world["first"])
        assert question_status(session, question) == "submitted"


@pytest.mark.parametrize("person", [TEACHER, ADMIN])
def test_only_students_can_save_an_answer(client, login, world, monkeypatch, person):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(person)
    response = client.post(save_url(world),
                           json={"question_id": world["first"], "code": "x"})
    assert response.status_code == 403
    assert submissions_for(client.application, world["session"]) == []


def test_saving_without_a_login_is_401(client, world):
    response = client.post(save_url(world),
                           json={"question_id": world["first"], "code": "x"})
    assert response.status_code == 401


def test_saving_after_the_deadline_is_409(client, login, world, monkeypatch):
    set_now(monkeypatch, DEADLINE)
    login(STUDENT)
    response = client.post(save_url(world),
                           json={"question_id": world["first"], "code": "x"})
    assert response.status_code == 409
    assert response.get_json()["message"] == "Time is up."
    assert submissions_for(client.application, world["session"]) == []


def test_saving_into_a_submitted_session_is_409(client, login, world, monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    save_every_answer(client, world)
    client.post(submit_url(world), json=answers(world))

    response = client.post(save_url(world),
                           json={"question_id": world["first"], "code": "late"})
    assert response.status_code == 409
    assert response.get_json()["message"] == "This exam session has ended."


def test_saving_a_question_from_another_exam_is_400(app, client, login, world, monkeypatch):
    with app.app_context():
        other_exam = Exam.create(world["teacher"], "Other", 30, opens_at=OPENS,
                                 closes_at=CLOSES, status="published")
        foreign = Question.create(other_exam.id, world["teacher"], "Foreign", "S")
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)

    response = client.post(save_url(world),
                           json={"question_id": foreign.id, "code": "x"})
    assert response.status_code == 400
    assert response.get_json()["message"] == "That question is not part of this exam."
    assert submissions_for(app, world["session"]) == []


@pytest.mark.parametrize("body", [{"question_id": "1", "code": "x"}, {"question_id": 1}])
def test_malformed_save_bodies_are_400(client, login, world, monkeypatch, body):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    assert client.post(save_url(world), json=body).status_code == 400
    assert submissions_for(client.application, world["session"]) == []


def test_a_save_body_that_is_not_an_object_is_400(client, login, world, monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    response = client.post(save_url(world), json=["not", "an", "object"])
    assert response.status_code == 400
    assert response.get_json()["message"] == "Send a JSON object with question_id and code."


# ---------- /student/exam-workspace opens the running session in place ----------

def test_exam_workspace_opens_the_active_session(client, login, world, monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    login(STUDENT)
    response = client.get("/student/exam-workspace")
    assert response.status_code == 200
    assert f'data-session-id="{world["session"]}"' in response.get_data(as_text=True)


def test_exam_workspace_without_a_session_still_renders(client, login, world,
                                                        monkeypatch):
    set_now(monkeypatch, STARTED + timedelta(minutes=5))
    run_sql(client.application, "UPDATE exam_sessions SET status = 'submitted' WHERE id = %s",
            (world["session"],))
    login(STUDENT)
    response = client.get("/student/exam-workspace")
    assert response.status_code == 200
    assert 'data-session-id=""' in response.get_data(as_text=True)

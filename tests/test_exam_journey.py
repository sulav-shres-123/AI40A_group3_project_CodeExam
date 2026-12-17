"""End to end: a teacher's scheduled exam reaches exactly the students of its classes.

One story, through the real HTTP routes, with the server clock moved by hand:
admin sets up two classes -> teacher writes, assigns (class A only) and publishes an exam ->
class A students see it and can take it in its window; class B never can -> a late starter
gets only the time left before closing -> a timed-out session is finished even with no worker
running -> ending early submits saved code -> the teacher sees who took it.
"""
from datetime import datetime, timedelta

import pytest

from app.database import get_db
from app.models.user import User
from tests.conftest import ADMIN, TEACHER

T0 = datetime(2026, 12, 20, 8, 0)                 # when the teacher sets the exam up
OPENS = T0 + timedelta(hours=1)
CLOSES = OPENS + timedelta(hours=2)
DURATION = 60
STUDENT_PASSWORD = "extra-pass-1"                 # make_user's password


def iso(moment):
    return moment.isoformat() + "Z"


@pytest.fixture
def clock_at(monkeypatch):
    """Usage:  clock_at(moment)  -> the server clock now reads that moment."""
    def move(moment):
        monkeypatch.setattr("app.services.clock.now", lambda: moment)
    return move


def signed_in(app, email, password):
    client = app.test_client()
    response = client.post("/login", data={"email": email, "password": password})
    assert response.status_code == 302, "login failed for " + email
    return client


def email_of(app, user_id):
    with app.app_context():
        return User.find_by_id(user_id).email


def my_exams(client):
    response = client.get("/api/student/exams")
    assert response.status_code == 200
    return {item["title"]: item for item in response.get_json()}


def session_row(app, session_id):
    with app.app_context():
        return get_db().fetch_one("SELECT * FROM exam_sessions WHERE id = %s", (session_id,))


def submissions(app, session_id):
    with app.app_context():
        return get_db().fetch_all(
            "SELECT question_id, code, auto_submitted, is_final FROM submissions"
            " WHERE session_id = %s ORDER BY id", (session_id,))


@pytest.fixture
def school(app, make_user, user_id, clock_at):
    """Admin: classes A and B for the teacher. Alice and Bob in A, Carol in B, Dave in none."""
    clock_at(T0)
    alice, bob, carol, dave = (make_user("student") for _ in range(4))
    admin = signed_in(app, ADMIN["email"], ADMIN["password"])
    class_ids = {}
    for section in ("A", "B"):
        response = admin.post("/api/classes", json={
            "name": "CS200", "section": section, "teacher_id": user_id(TEACHER)})
        assert response.status_code == 201
        class_ids[section] = response.get_json()["id"]
    for student, section in ((alice, "A"), (bob, "A"), (carol, "B")):
        response = admin.post(f"/api/classes/{class_ids[section]}/students",
                              json={"student_id": student})
        assert response.status_code == 200
    return {"admin": admin, "classes": class_ids,
            "alice": alice, "bob": bob, "carol": carol, "dave": dave}


@pytest.fixture
def exam(app, school, clock_at):
    """Teacher: an exam opening in an hour, assigned to class A only, published."""
    clock_at(T0)
    teacher = signed_in(app, TEACHER["email"], TEACHER["password"])
    created = teacher.post("/api/exams", json={
        "title": "Unit test", "duration_minutes": DURATION,
        "opens_at": iso(OPENS), "closes_at": iso(CLOSES)})
    assert created.status_code == 201
    exam_id = created.get_json()["id"]
    question = teacher.post(f"/api/exams/{exam_id}/questions", json={
        "title": "Echo", "statement": "Print the input.", "points": 10}).get_json()
    for test in ({"stdin": "a", "expected_stdout": "a", "is_hidden": False},
                 {"stdin": "b", "expected_stdout": "b", "is_hidden": True}):
        assert teacher.post(f"/api/questions/{question['id']}/tests", json=test).status_code == 201
    assert teacher.put(f"/api/exams/{exam_id}/classes",
                       json={"class_ids": [school["classes"]["A"]]}).status_code == 200
    assert teacher.post(f"/api/exams/{exam_id}/publish").status_code == 200
    return {"id": exam_id, "question": question["id"], "teacher": teacher}


def student(app, school, name):
    return signed_in(app, email_of(app, school[name]), STUDENT_PASSWORD)


# ---------- who sees it ----------

def test_class_a_sees_the_exam_before_it_opens_but_cannot_start(app, school, exam):
    alice = student(app, school, "alice")
    listed = my_exams(alice)["Unit test"]
    assert listed["state"] == "upcoming"
    assert listed["opens_at"] == OPENS.isoformat()

    response = alice.post(f"/api/exams/{exam['id']}/start")
    assert response.status_code == 409
    assert response.get_json()["message"] == "This exam hasn't opened yet."


def test_other_classes_and_unassigned_students_never_see_it(app, school, exam, clock_at):
    clock_at(OPENS + timedelta(minutes=5))
    for name in ("carol", "dave"):
        outsider = student(app, school, name)
        assert my_exams(outsider) == {}
        assert outsider.get(f"/api/exams/{exam['id']}/instructions").status_code == 403
        assert outsider.post(f"/api/exams/{exam['id']}/start").status_code == 403


def test_a_student_added_to_the_class_later_sees_it_at_once(app, school, exam, clock_at):
    clock_at(OPENS + timedelta(minutes=5))
    dave = student(app, school, "dave")
    assert my_exams(dave) == {}

    school["admin"].post(f"/api/classes/{school['classes']['A']}/students",
                         json={"student_id": school["dave"]})
    assert my_exams(dave)["Unit test"]["state"] == "open"
    assert dave.post(f"/api/exams/{exam['id']}/start").status_code == 201


def test_the_dashboard_names_the_students_class_and_teacher(app, school, exam):
    alice = student(app, school, "alice")
    courses = alice.get("/api/student/overview").get_json()["courses"]
    assert courses == [{"code": "CS200 – A", "teacher": TEACHER["name"]}]

    dave = student(app, school, "dave")
    assert dave.get("/api/student/overview").get_json()["courses"] == []


# ---------- taking it in time ----------

def test_a_class_a_student_takes_the_exam_in_its_window(app, school, exam, clock_at):
    started = OPENS + timedelta(minutes=5)
    clock_at(started)
    alice = student(app, school, "alice")
    assert my_exams(alice)["Unit test"]["state"] == "open"

    response = alice.post(f"/api/exams/{exam['id']}/start")
    assert response.status_code == 201
    session = response.get_json()
    assert session["deadline_at"] == (started + timedelta(minutes=DURATION)).isoformat()
    assert session["seconds_left"] == DURATION * 60
    assert my_exams(alice)["Unit test"]["state"] == "in_progress"

    sid = session["session_id"]
    assert alice.put(f"/api/sessions/{sid}/questions/{exam['question']}/code",
                     json={"code": "print(input())"}).status_code == 201
    clock_at(started + timedelta(minutes=30))
    response = alice.post(f"/api/sessions/{sid}/submit", json={"answers": [
        {"question_id": exam["question"], "code": "print(input())"}]})
    assert response.status_code == 200
    assert my_exams(alice)["Unit test"]["state"] == "submitted"


def test_a_late_starter_only_gets_the_time_left_before_closing(app, school, exam, clock_at):
    started = CLOSES - timedelta(minutes=20)
    clock_at(started)
    bob = student(app, school, "bob")
    session = bob.post(f"/api/exams/{exam['id']}/start").get_json()
    assert session["deadline_at"] == CLOSES.isoformat()
    assert session["seconds_left"] == 20 * 60


def test_nobody_can_start_after_it_closes(app, school, exam, clock_at):
    clock_at(CLOSES)
    bob = student(app, school, "bob")
    assert my_exams(bob)["Unit test"]["state"] == "closed"
    response = bob.post(f"/api/exams/{exam['id']}/start")
    assert response.status_code == 409
    assert response.get_json()["message"] == "This exam has closed."


def test_a_timed_out_session_is_finished_without_the_worker(app, school, exam, clock_at):
    started = OPENS + timedelta(minutes=5)
    clock_at(started)
    alice = student(app, school, "alice")
    sid = alice.post(f"/api/exams/{exam['id']}/start").get_json()["session_id"]
    alice.put(f"/api/sessions/{sid}/questions/{exam['question']}/code",
              json={"code": "print('saved before time ran out')"})

    # The tab is closed and no worker is running. Time runs out.
    clock_at(started + timedelta(minutes=DURATION, seconds=1))
    assert session_row(app, sid)["status"] == "active"

    assert my_exams(alice)["Unit test"]["state"] == "submitted"   # not stuck "in progress"
    assert session_row(app, sid)["status"] == "submitted"
    assert [(row["code"], row["auto_submitted"]) for row in submissions(app, sid)] == [
        ("print('saved before time ran out')", 1)]


def test_the_teacher_sees_exactly_the_class_a_students(app, school, exam, clock_at):
    clock_at(OPENS + timedelta(minutes=5))
    student(app, school, "alice").post(f"/api/exams/{exam['id']}/start")

    response = exam["teacher"].get(f"/api/exams/{exam['id']}/sessions")
    assert response.status_code == 200
    seen = {row["student_id"]: row["status"] for row in response.get_json()["students"]}
    assert seen == {school["alice"]: "active", school["bob"]: "not_started"}

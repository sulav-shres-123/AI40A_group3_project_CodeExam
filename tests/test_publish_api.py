"""US-08: assign an exam to classes, publish it and unpublish it again."""
from datetime import datetime, timedelta

import pytest

from app.database import get_db
from app.models.exam import Exam
from app.models.question import Question
from app.models.school_class import SchoolClass
from app.models.test_case import TestCase
from tests.conftest import STUDENT, TEACHER

OPENS = datetime(2026, 12, 10, 9, 0)
CLOSES = datetime(2026, 12, 10, 11, 0)


# ---------- helpers ----------

def _create_exam(client, title="Midterm", **overrides):
    body = {"title": title, "duration_minutes": 60,
            "opens_at": OPENS.isoformat(), "closes_at": CLOSES.isoformat()}
    body.update(overrides)
    response = client.post("/api/exams", json=body)
    assert response.status_code == 201, response.get_json()
    return response.get_json()


def _assign(app, exam_id, *class_ids):
    with app.app_context():
        Exam.find_by_id(exam_id).set_classes(class_ids)


def _add_question(app, exam_id, *, hidden=True):
    with app.app_context():
        exam = Exam.find_by_id(exam_id)
        question = Question.create(exam.id, exam.teacher_id, "Reverse",
                                   "Reverse the input.", points=10)
        TestCase.create(question.id, "in", "out", is_hidden=hidden)
        return question.id


def _make_publishable(app, exam_id, *class_ids):
    _assign(app, exam_id, *class_ids)
    _add_question(app, exam_id)


def _start_session(app, exam_id, student_id):
    with app.app_context():
        db = get_db()
        with db.transaction():
            db.execute(
                "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at)"
                " VALUES (%s, %s, %s, %s)",
                (exam_id, student_id, OPENS, OPENS + timedelta(minutes=60)))


def _stored_class_ids(app, exam_id):
    with app.app_context():
        return Exam.find_by_id(exam_id).class_ids()


def _stored_status(app, exam_id):
    with app.app_context():
        return Exam.find_by_id(exam_id).status


def _login_as_user(client, app, user_id):
    with app.app_context():
        email = get_db().fetch_one("SELECT email FROM users WHERE id = %s",
                                   (user_id,))["email"]
    client.post("/login", data={"email": email, "password": "extra-pass-1"})


@pytest.fixture
def world(app, user_id, make_user):
    """TEACHER's draft with a window, two of their classes (A holds STUDENT, B holds an
    outsider) and another teacher's class."""
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    other_teacher = make_user("teacher")
    outsider = make_user("student")
    with app.app_context():
        exam = Exam.create(teacher, "Midterm", 60, opens_at=OPENS, closes_at=CLOSES)
        class_a = SchoolClass.create("CS200", "A", teacher)
        class_b = SchoolClass.create("CS200", "B", teacher)
        class_other = SchoolClass.create("CS300", "A", other_teacher)
        class_a.add_student(student)
        class_b.add_student(outsider)
    return {"exam": exam.id, "class_a": class_a.id, "class_b": class_b.id,
            "class_other": class_other.id, "student": student, "outsider": outsider,
            "teacher": teacher, "other_teacher": other_teacher}


# ---------- PUT /api/exams/<id>/classes ----------

def test_assigning_classes_replaces_the_previous_list(client, login, world):
    login(TEACHER)
    response = client.put(f"/api/exams/{world['exam']}/classes",
                          json={"class_ids": [world["class_b"], world["class_a"]]})
    assert response.status_code == 200
    assert response.get_json() == {
        "class_ids": [world["class_a"], world["class_b"]]}

    response = client.put(f"/api/exams/{world['exam']}/classes",
                          json={"class_ids": [world["class_a"]]})
    assert response.status_code == 200
    assert response.get_json() == {"class_ids": [world["class_a"]]}


def test_an_empty_list_removes_every_class(app, client, login, world):
    login(TEACHER)
    client.put(f"/api/exams/{world['exam']}/classes",
               json={"class_ids": [world["class_a"]]})
    response = client.put(f"/api/exams/{world['exam']}/classes", json={"class_ids": []})
    assert response.status_code == 200
    assert response.get_json() == {"class_ids": []}
    assert _stored_class_ids(app, world["exam"]) == []


def test_duplicate_class_ids_are_ignored(app, client, login, world):
    login(TEACHER)
    response = client.put(f"/api/exams/{world['exam']}/classes",
                          json={"class_ids": [world["class_a"], world["class_b"],
                                              world["class_a"], world["class_b"]]})
    assert response.get_json() == {
        "class_ids": [world["class_a"], world["class_b"]]}
    assert _stored_class_ids(app, world["exam"]) == [world["class_a"], world["class_b"]]


def test_an_unknown_class_id_is_400(app, client, login, world):
    login(TEACHER)
    response = client.put(f"/api/exams/{world['exam']}/classes",
                          json={"class_ids": [world["class_a"], 99999]})
    assert response.status_code == 400
    assert "class_ids" in response.get_json()["fields"]
    assert _stored_class_ids(app, world["exam"]) == []


def test_another_teachers_class_is_403(app, client, login, world):
    login(TEACHER)
    response = client.put(f"/api/exams/{world['exam']}/classes",
                          json={"class_ids": [world["class_other"]]})
    assert response.status_code == 403
    assert _stored_class_ids(app, world["exam"]) == []


@pytest.mark.parametrize("payload", [
    {},
    {"class_ids": "1"},
    {"class_ids": 1},
    {"class_ids": [None]},
    {"class_ids": [0]},
    {"class_ids": ["abc"]},
])
def test_class_ids_must_be_a_list_of_positive_ids(client, login, world, payload):
    login(TEACHER)
    response = client.put(f"/api/exams/{world['exam']}/classes", json=payload)
    assert response.status_code == 400
    assert "class_ids" in response.get_json()["fields"]


def test_a_non_json_body_is_rejected(client, login, world):
    login(TEACHER)
    response = client.put(f"/api/exams/{world['exam']}/classes",
                          data="not json", content_type="application/json")
    assert response.status_code == 400


def test_classes_cannot_change_after_a_student_started(app, client, login, world):
    login(TEACHER)
    client.put(f"/api/exams/{world['exam']}/classes",
               json={"class_ids": [world["class_a"]]})
    _start_session(app, world["exam"], world["student"])

    response = client.put(f"/api/exams/{world['exam']}/classes",
                          json={"class_ids": [world["class_b"]]})
    assert response.status_code == 409
    assert "started" in response.get_json()["message"]
    assert _stored_class_ids(app, world["exam"]) == [world["class_a"]]


def test_assigning_classes_is_audited(client, login, world, audit_rows):
    login(TEACHER)
    client.put(f"/api/exams/{world['exam']}/classes",
               json={"class_ids": [world["class_b"], world["class_a"]]})
    row = audit_rows()[-1]
    assert row["action"] == "exam.classes_set"
    assert row["actor_id"] == world["teacher"]
    assert row["target_type"] == "exam"
    assert row["target_id"] == world["exam"]
    assert row["details"] == {"class_ids": [world["class_a"], world["class_b"]]}


# ---------- GET /api/exams/<id>/publish-check ----------

def test_publish_check_on_an_empty_draft_lists_every_problem(app, client, login, world):
    login(TEACHER)
    with app.app_context():
        exam = Exam.create(world["teacher"], "Bare draft", 60)
    _add_question(app, exam.id, hidden=False)

    body = client.get(f"/api/exams/{exam.id}/publish-check").get_json()
    assert body["can_publish"] is False
    assert body["problems"] == [
        "Assign at least one class.",
        "Set the open and close time.",
        "Question 1 has no hidden test.",
    ]


def test_publish_check_is_clean_for_a_publishable_exam(app, client, login, world):
    login(TEACHER)
    _make_publishable(app, world["exam"], world["class_a"])
    body = client.get(f"/api/exams/{world['exam']}/publish-check").get_json()
    assert body == {"can_publish": True, "problems": []}


def test_a_backwards_window_is_reported(app, client, login, world):
    login(TEACHER)
    with app.app_context():
        exam = Exam.create(world["teacher"], "Backwards", 60,
                           opens_at=CLOSES, closes_at=OPENS)
    _make_publishable(app, exam.id, world["class_a"])
    problems = client.get(f"/api/exams/{exam.id}/publish-check").get_json()["problems"]
    assert problems == ["The close time must be after the open time."]


# ---------- POST /api/exams/<id>/publish ----------

def test_publishing_a_valid_exam(app, client, login, world, audit_rows):
    login(TEACHER)
    _make_publishable(app, world["exam"], world["class_a"])

    response = client.post(f"/api/exams/{world['exam']}/publish")
    assert response.status_code == 200
    assert response.get_json()["status"] == "published"
    assert _stored_status(app, world["exam"]) == "published"

    row = audit_rows()[-1]
    assert row["action"] == "exam.published"
    assert row["actor_id"] == world["teacher"]
    assert row["target_type"] == "exam"
    assert row["target_id"] == world["exam"]


def test_publishing_with_problems_is_409(app, client, login, world):
    login(TEACHER)
    response = client.post(f"/api/exams/{world['exam']}/publish")
    assert response.status_code == 409
    body = response.get_json()
    assert body["fields"]["publish"]
    assert body["problems"] == ["Assign at least one class.", "The exam has no questions."]
    assert _stored_status(app, world["exam"]) == "draft"


def test_publishing_an_already_published_exam_is_409(app, client, login, world):
    login(TEACHER)
    _make_publishable(app, world["exam"], world["class_a"])
    assert client.post(f"/api/exams/{world['exam']}/publish").status_code == 200

    response = client.post(f"/api/exams/{world['exam']}/publish")
    assert response.status_code == 409


# ---------- POST /api/exams/<id>/unpublish ----------

def test_unpublishing_returns_the_exam_to_draft(app, client, login, world, audit_rows):
    login(TEACHER)
    _make_publishable(app, world["exam"], world["class_a"])
    assert client.post(f"/api/exams/{world['exam']}/publish").status_code == 200

    response = client.post(f"/api/exams/{world['exam']}/unpublish")
    assert response.status_code == 200
    assert response.get_json()["status"] == "draft"
    assert _stored_status(app, world["exam"]) == "draft"

    row = audit_rows()[-1]
    assert row["action"] == "exam.unpublished"
    assert row["actor_id"] == world["teacher"]
    assert row["target_id"] == world["exam"]


def test_unpublishing_a_draft_is_409(client, login, world):
    login(TEACHER)
    assert client.post(f"/api/exams/{world['exam']}/unpublish").status_code == 409


def test_unpublishing_after_a_student_started_is_409(app, client, login, world):
    login(TEACHER)
    _make_publishable(app, world["exam"], world["class_a"])
    assert client.post(f"/api/exams/{world['exam']}/publish").status_code == 200
    _start_session(app, world["exam"], world["student"])

    response = client.post(f"/api/exams/{world['exam']}/unpublish")
    assert response.status_code == 409
    assert _stored_status(app, world["exam"]) == "published"


# ---------- the shared student access rule ----------

def test_a_student_in_an_assigned_class_can_open_the_exam(app, client, login, world):
    login(TEACHER)
    _make_publishable(app, world["exam"], world["class_a"])
    client.post(f"/api/exams/{world['exam']}/publish")

    login(STUDENT)
    assert client.get(f"/api/exams/{world['exam']}/instructions").status_code == 200


def test_a_student_outside_the_assigned_classes_is_403(app, client, login, world):
    login(TEACHER)
    _make_publishable(app, world["exam"], world["class_a"])
    client.post(f"/api/exams/{world['exam']}/publish")

    _login_as_user(client, app, world["outsider"])
    assert client.get(f"/api/exams/{world['exam']}/instructions").status_code == 403


def test_a_draft_exam_is_refused_to_students(client, login, world):
    login(STUDENT)
    assert client.get(f"/api/exams/{world['exam']}/instructions").status_code == 404


# ---------- refusals shared by all four endpoints ----------

ENDPOINTS = [
    ("put", "/api/exams/{exam}/classes", {"class_ids": []}),
    ("get", "/api/exams/{exam}/publish-check", None),
    ("post", "/api/exams/{exam}/publish", None),
    ("post", "/api/exams/{exam}/unpublish", None),
]


@pytest.mark.parametrize("method, url, body", ENDPOINTS)
def test_visitors_get_401(client, world, method, url, body):
    response = getattr(client, method)(url.format(exam=world["exam"]), json=body)
    assert response.status_code == 401


@pytest.mark.parametrize("method, url, body", ENDPOINTS)
def test_students_get_403(client, login, world, method, url, body):
    login(STUDENT)
    response = getattr(client, method)(url.format(exam=world["exam"]), json=body)
    assert response.status_code == 403


@pytest.mark.parametrize("method, url, body", ENDPOINTS)
def test_another_teacher_gets_403(app, client, world, method, url, body):
    _login_as_user(client, app, world["other_teacher"])
    response = getattr(client, method)(url.format(exam=world["exam"]), json=body)
    assert response.status_code == 403


@pytest.mark.parametrize("method, url, body", ENDPOINTS)
def test_a_missing_exam_is_404(client, login, world, method, url, body):
    login(TEACHER)
    response = getattr(client, method)(url.format(exam=99999), json=body)
    assert response.status_code == 404

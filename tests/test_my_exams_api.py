"""US-10: a teacher lists their exams with status, classes and question totals."""
from app.database import get_db
from app.models.exam import Exam
from app.models.school_class import SchoolClass
from app.models.user import User
from tests.conftest import ADMIN, STUDENT, TEACHER

ITEM_FIELDS = {"id", "title", "status", "opens_at", "closes_at", "duration_minutes",
               "classes", "question_count", "total_points"}


def _create_exam(client, title, **overrides):
    response = client.post("/api/exams", json={"title": title, "duration_minutes": 60,
                                               **overrides})
    assert response.status_code == 201
    return response.get_json()


def _other_teacher(app, make_user):
    teacher_id = make_user("teacher")
    with app.app_context():
        user = User.find_by_id(teacher_id)
    return {"name": user.name, "email": user.email, "password": "extra-pass-1"}


def _set_status(app, exam_id, status):
    with app.app_context():
        Exam.find_by_id(exam_id).set_status(status)


def _assign(app, exam_id, *class_ids):
    with app.app_context():
        db = get_db()
        with db.transaction():
            for class_id in class_ids:
                db.execute("INSERT INTO exam_classes (exam_id, class_id) VALUES (%s, %s)",
                           (exam_id, class_id))


def test_teacher_sees_only_their_exams_and_admin_sees_all(client, app, login, make_user):
    login(TEACHER)
    mine = _create_exam(client, "Teacher A exam")

    other = _other_teacher(app, make_user)
    login(other)
    theirs = _create_exam(client, "Teacher B exam")

    login(TEACHER)
    body = client.get("/api/exams").get_json()
    assert [item["id"] for item in body] == [mine["id"]]
    assert ITEM_FIELDS <= set(body[0])
    assert "teacher_name" not in body[0]

    login(ADMIN)
    everything = client.get("/api/exams").get_json()
    assert {item["id"] for item in everything} == {mine["id"], theirs["id"]}
    by_id = {item["id"]: item for item in everything}
    assert by_id[mine["id"]]["teacher_name"] == TEACHER["name"]
    assert by_id[theirs["id"]]["teacher_name"] == other["name"]


def test_status_filter_and_archived_hidden_by_default(client, app, login):
    login(TEACHER)
    draft = _create_exam(client, "Draft exam")
    published = _create_exam(client, "Published exam")
    closed = _create_exam(client, "Closed exam")
    archived = _create_exam(client, "Archived exam")
    _set_status(app, published["id"], "published")
    _set_status(app, closed["id"], "closed")
    _set_status(app, archived["id"], "archived")

    default = client.get("/api/exams").get_json()
    assert {item["id"] for item in default} == {draft["id"], published["id"], closed["id"]}

    drafts = client.get("/api/exams?status=draft").get_json()
    assert [item["id"] for item in drafts] == [draft["id"]]

    archived_only = client.get("/api/exams?status=archived").get_json()
    assert [item["id"] for item in archived_only] == [archived["id"]]

    bad = client.get("/api/exams?status=banana")
    assert bad.status_code == 400
    assert "status" in bad.get_json()["fields"]


def test_classes_question_count_and_total_points(client, app, login, user_id):
    teacher_id = user_id(TEACHER)
    login(TEACHER)
    exam = _create_exam(client, "Two classes exam")
    with app.app_context():
        class_a = SchoolClass.create("CS101", "A", teacher_id)
        class_b = SchoolClass.create("CS102", "B", teacher_id)
    _assign(app, exam["id"], class_a.id, class_b.id)
    for points in (10, 20, 30):
        response = client.post(f"/api/exams/{exam['id']}/questions",
                               json={"title": f"Question {points}", "statement": "Do it.",
                                     "points": points})
        assert response.status_code == 201

    item = client.get("/api/exams").get_json()[0]

    assert {(school_class["name"], school_class["section"])
            for school_class in item["classes"]} == {("CS101", "A"), ("CS102", "B")}
    assert set(item["classes"][0]) == {"id", "name", "section"}
    assert item["question_count"] == 3
    assert item["total_points"] == 60.0


def test_sort_puts_exams_without_opens_at_last(client, login):
    login(TEACHER)
    later = _create_exam(client, "Later", opens_at="2026-12-12T09:00:00",
                         closes_at="2026-12-12T10:00:00")
    unscheduled = _create_exam(client, "Whenever")
    earlier = _create_exam(client, "Earlier", opens_at="2026-12-11T09:00:00",
                           closes_at="2026-12-11T10:00:00")

    items = client.get("/api/exams").get_json()

    assert [item["id"] for item in items] == [earlier["id"], later["id"], unscheduled["id"]]


def test_students_cannot_list_exams(client, login):
    login(STUDENT)
    assert client.get("/api/exams").status_code == 403


def test_visitors_are_refused(client):
    response = client.get("/api/exams")
    assert response.status_code == 401
    assert response.get_json()["error"] == "login_required"
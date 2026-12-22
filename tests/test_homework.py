"""US-58/59: homework opens in the untimed practice editor, keeps drafts, accepts late work."""
from datetime import datetime, timedelta

from werkzeug.datastructures import MultiDict

from app.controllers.api import homework_api
from app.models.homework_attempt import HomeworkAttempt
from app.models.homework_draft import HomeworkDraft
from app.models.practice_attempt import PracticeAttempt
from app.models.question import Question
from app.models.school_class import SchoolClass
from app.models.submission import Submission
from app.models.test_case import TestCase as Case
from app.services.sandbox import ACCEPTED, WRONG_ANSWER, TestRunResult
from tests.conftest import STUDENT, TEACHER

NOW = datetime(2026, 12, 22, 12, 0)
DUE = NOW - timedelta(hours=1)


def _set_now(monkeypatch, moment):
    monkeypatch.setattr("app.services.clock.now", lambda: moment)


def _scene(app, user_id, *, due_at=DUE, hidden=False, title="Linked list homework"):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        student_id = user_id(STUDENT)
        school_class = SchoolClass.create("CS200", "A", teacher_id)
        school_class.add_student(student_id)
        question = Question.create(
            exam_id=None, author_id=teacher_id, title="Reverse list",
            statement="Print the reversed list.", starter_code="print([])\n",
            points=10, position=1, topic="Lists", difficulty="Easy")
        Case.create(question.id, "1 2 3\n", "3 2 1\n", is_hidden=False)
        if hidden:
            Case.create(question.id, "4 5\n", "5 4\n", is_hidden=True)
        homework = _create_homework(teacher_id, school_class.id, title, due_at)
        homework.set_questions([question.id])
        return {
            "class_id": school_class.id,
            "question_id": question.id,
            "homework_id": homework.id,
            "teacher_id": teacher_id,
            "student_id": student_id,
        }


def _create_homework(teacher_id, class_id, title, due_at):
    from app.models.homework_assignment import HomeworkAssignment
    return HomeworkAssignment.create(teacher_id, class_id, title, due_at)


def _accepted(question, code):
    tests = Case.all_for_question(question.id)
    return tests, [
        TestRunResult(test.id, ACCEPTED, f"out-{index}", "", 10, 1000, f"tok-{index}")
        for index, test in enumerate(tests, start=1)
    ]


def _form(school_class_id, question_ids, **overrides):
    if isinstance(question_ids, (int, str)):
        question_ids = [question_ids]
    values = {
        "title": "Week 2 homework",
        "class_id": str(school_class_id),
        "due_at": "2026-12-20T10:00",
        "question_ids": [str(question_id) for question_id in question_ids],
    }
    values.update(overrides)
    return MultiDict([(key, item) for key, items in values.items()
                      for item in (items if isinstance(items, list) else [items])])


# ---------- teacher assigns homework (US-58) ----------

def test_teacher_assigns_homework_from_the_homework_page(app, client, login, user_id):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        school_class = SchoolClass.create("CS200", "A", teacher_id)
        question = Question.create(exam_id=None, author_id=teacher_id, title="Two sum",
                                   statement="Print 5.", position=1)
        class_id, question_id = school_class.id, question.id

    login(TEACHER)
    page = client.get("/homework/new").get_data(as_text=True)
    assert "Assign homework" in page
    assert 'id="homeworkForm"' in page
    assert 'name="due_at"' in page
    assert "Two sum" in page

    response = client.post("/homework/new",
                           data=_form(class_id, [question_id], title="Week 2 homework"))
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/homework/new")

    with app.app_context():
        from app.models.homework_assignment import HomeworkAssignment
        items = HomeworkAssignment.list_for_teacher(user_id(TEACHER))
        assert len(items) == 1
        homework = items[0]
        assert homework.title == "Week 2 homework"
        assert homework.class_id == class_id
        assert homework.due_at == datetime(2026, 12, 20, 10, 0)
        assert homework.question_ids() == [question_id]

    page = client.get("/homework/new").get_data(as_text=True)
    assert "Week 2 homework" in page
    assert "CS200" in page


def test_teacher_homework_form_validates_own_class_and_practice_questions(
        app, client, login, user_id, make_user):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        school_class = SchoolClass.create("CS200", "A", teacher_id)
        other_class = SchoolClass.create("CS300", "B", make_user("teacher"))
        practice = Question.create(exam_id=None, author_id=teacher_id, title="Practice",
                                   statement="Do it.", position=1)
        from app.models.exam import Exam
        exam = Exam.create(teacher_id, "Midterm", 60)
        exam_question = Question.create(exam_id=exam.id, author_id=teacher_id,
                                        title="Exam Question", statement="No.",
                                        position=1)
        ok_ids = (school_class.id, practice.id)
        bad_class = (other_class.id, practice.id)
        exam_ids = (school_class.id, exam_question.id)

    login(TEACHER)
    invalid_forms = [
        _form(*ok_ids, title=""),
        _form(*ok_ids, due_at=""),
        _form(*ok_ids, due_at="not-a-date"),
        _form(ok_ids[0], [], title="Week 2 homework"),
        _form(*bad_class),
        _form(*exam_ids),
    ]
    for data in invalid_forms:
        assert client.post("/homework/new", data=data).status_code == 400

    with app.app_context():
        assert Question.find_by_id(practice.id).exam_id is None
        from app.models.homework_assignment import HomeworkAssignment
        assert HomeworkAssignment.list_for_teacher(user_id(TEACHER)) == []

    created = client.post("/homework/new", data=_form(*ok_ids))
    assert created.status_code == 302
    with app.app_context():
        from app.models.homework_assignment import HomeworkAssignment
        assert len(HomeworkAssignment.list_for_teacher(user_id(TEACHER))) == 1


def test_teacher_edits_own_homework_and_other_teachers_cannot(
        app, client, login, user_id, make_user):
    scene = _scene(app, user_id)
    other_teacher = make_user("teacher")
    with app.app_context():
        other_class = SchoolClass.create("CS300", "B", other_teacher)
        other_class_id = other_class.id

    login(TEACHER)
    page = client.get(f"/homework/{scene['homework_id']}/edit")
    assert page.status_code == 200
    assert "Linked list homework" in page.get_data(as_text=True)

    response = client.post(
        f"/homework/{scene['homework_id']}/edit",
        data=_form(scene["class_id"], [scene["question_id"]], title="Updated homework",
                   class_id=str(other_class_id)))
    assert response.status_code == 400

    response = client.post(
        f"/homework/{scene['homework_id']}/edit",
        data=_form(scene["class_id"], [scene["question_id"]], title="Updated homework"))
    assert response.status_code == 302
    with app.app_context():
        from app.models.homework_assignment import HomeworkAssignment
        assert HomeworkAssignment.find_by_id(scene["homework_id"]).title == "Updated homework"

    login({"name": "Other Teacher", "email": "extra1-teacher@test.local",
           "password": "extra-pass-1"})
    assert client.get(f"/homework/{scene['homework_id']}/edit").status_code == 403
    assert client.post(
        f"/homework/{scene['homework_id']}/edit",
        data=_form(scene["class_id"], [scene["question_id"]], title="Stolen")).status_code == 403
    assert client.get("/homework/999999/edit").status_code == 404


# ---------- opening homework in the practice editor ----------

def test_homework_opens_in_the_untimed_practice_editor_with_due_date(
        app, client, login, user_id, monkeypatch):
    _set_now(monkeypatch, NOW)
    scene = _scene(app, user_id, due_at=NOW + timedelta(days=1),
                   title="Linked list practice")

    login(STUDENT)
    response = client.get(f"/homework/{scene['homework_id']}")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert 'data-mode="practice"' in page
    assert f'data-homework-id="{scene["homework_id"]}"' in page
    assert f'data-question-id="{scene["question_id"]}"' in page
    assert "2026-12-23 12:00 UTC" in page
    assert 'id="homeworkDueDate"' in page
    assert 'id="editor"' in page
    assert 'id="runCode"' in page
    assert 'id="submitAttempt"' in page
    assert 'id="autosave"' in page
    assert "exam_workspace.js" in page
    assert "No timer" in page
    assert "Late attempts are accepted and marked as late." in page
    assert "Submit Exam" not in page
    assert "examTimer" not in page
    assert "/api/sessions" not in page
    assert response.headers["Cross-Origin-Opener-Policy"] == "same-origin"
    assert response.headers["Cross-Origin-Embedder-Policy"] == "require-corp"


def test_past_due_homework_still_opens_and_says_late_is_accepted(
        app, client, login, user_id, monkeypatch):
    _set_now(monkeypatch, NOW)
    scene = _scene(app, user_id, due_at=DUE)

    login(STUDENT)
    response = client.get(f"/homework/{scene['homework_id']}")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "2026-12-22 11:00 UTC" in page
    assert "Past due" in page
    assert 'id="homeworkLateBadge"' in page


def test_student_practice_home_lists_assigned_homework_with_due_date(
        app, client, login, user_id, monkeypatch):
    _set_now(monkeypatch, NOW)
    scene = _scene(app, user_id, due_at=DUE, title="Week 3 homework")
    login(STUDENT)
    page = client.get("/student/practice").get_data(as_text=True)
    assert "Week 3 homework" in page
    assert "2026-12-22 11:00 UTC" in page
    assert "Past due" in page
    assert f'/homework/{scene["homework_id"]}' in page


# ---------- class restriction ----------

def test_only_students_in_the_assigned_class_can_open_homework(
        app, client, login, user_id, make_user, monkeypatch):
    _set_now(monkeypatch, NOW)
    scene = _scene(app, user_id)
    outsider_id = make_user("student")
    with app.app_context():
        other_class = SchoolClass.create("CS999", "Z", scene["teacher_id"])
        other_class.add_student(outsider_id)

    login(STUDENT)
    assert client.get(f"/homework/{scene['homework_id']}").status_code == 200
    assert client.get(f"/api/homework/{scene['homework_id']}").status_code == 200
    assert client.get("/api/homework").get_json()["homework"][0]["id"] == scene["homework_id"]

    outsider = {"name": "Extra student 1", "email": "extra1-student@test.local",
                "password": "extra-pass-1"}
    login(outsider)
    assert client.get(f"/homework/{scene['homework_id']}").status_code == 403
    assert client.get(f"/api/homework/{scene['homework_id']}").status_code == 403
    assert client.put(f"/api/homework/{scene['homework_id']}/draft",
                      json={"code": "print(1)"}).status_code == 403
    assert client.post(f"/api/homework/{scene['homework_id']}/attempt",
                       json={"code": "print(1)"}).status_code == 403
    assert client.get("/api/homework").get_json()["homework"] == []


def test_homework_pages_and_apis_require_student_login(app, client, login, user_id):
    scene = _scene(app, user_id)
    assert client.get(f"/homework/{scene['homework_id']}").status_code == 302
    assert client.get("/api/homework").status_code == 401
    assert client.post(f"/api/homework/{scene['homework_id']}/attempt",
                       json={"code": "print(1)"}).status_code == 401
    assert client.get("/homework/999999").status_code == 302

    login(STUDENT)
    assert client.get("/homework/999999").status_code == 404
    assert client.get("/api/homework/999999").status_code == 404

    login(TEACHER)
    assert client.get(f"/homework/{scene['homework_id']}").status_code == 403
    assert client.get("/api/homework").status_code == 403
    login(STUDENT)
    assert client.get("/homework/new").status_code == 403


# ---------- saved work persists across leave and return ----------

def test_saved_draft_persists_and_restores_when_student_returns(
        app, client, login, user_id, monkeypatch):
    _set_now(monkeypatch, NOW)
    scene = _scene(app, user_id)
    url = f"/api/homework/{scene['homework_id']}/draft"

    login(STUDENT)
    response = client.put(url, json={"question_id": scene["question_id"],
                                     "code": "print('saved half')"})
    assert response.status_code == 200
    body = response.get_json()
    assert body["code"] == "print('saved half')"
    assert body["question_id"] == scene["question_id"]
    assert body["saved_at"] == NOW.isoformat()

    # Leave and come back: a fresh login still reads the saved code from the API.
    client.post("/logout")
    login(STUDENT)
    detail = client.get(f"/api/homework/{scene['homework_id']}").get_json()
    assert detail["id"] == scene["homework_id"]
    assert detail["due_at"] == DUE.isoformat()
    assert detail["is_late"] is True
    assert detail["saved_code"] == "print('saved half')"
    question = detail["questions"][0]
    assert question["saved_code"] == "print('saved half')"
    assert question["saved_at"] == NOW.isoformat()

    # The same editor page opens again with the homework id so JS reloads the draft.
    page = client.get(f"/homework/{scene['homework_id']}").get_data(as_text=True)
    assert f'data-homework-id="{scene["homework_id"]}"' in page

    updated = client.put(url, json={"question_id": scene["question_id"],
                                    "code": "print('finished')"}).get_json()
    assert updated["code"] == "print('finished')"

    # The /code alias used by the workspace autosave writes the same draft.
    assert client.put(f"/api/homework/{scene['homework_id']}/code",
                      json={"code": "print('alias')"}).status_code == 200
    with app.app_context():
        assert HomeworkDraft.find_for(scene["homework_id"], scene["student_id"],
                                      scene["question_id"]).code == "print('alias')"


def test_draft_rejects_missing_text_and_questions_outside_the_homework(
        app, client, login, user_id, monkeypatch):
    _set_now(monkeypatch, NOW)
    scene = _scene(app, user_id)
    with app.app_context():
        other = Question.create(exam_id=None, author_id=scene["teacher_id"],
                                title="Other", statement="Other.", position=2)
        other_id = other.id

    login(STUDENT)
    url = f"/api/homework/{scene['homework_id']}/draft"
    assert client.put(url, json={"code": 123}).status_code == 400
    assert client.put(url, json={"code": "x" * 20001}).status_code == 400
    assert client.put(url, json={"question_id": other_id, "code": "print(1)"}).status_code == 404


# ---------- attempts past due are accepted and marked late ----------

def test_late_attempt_is_accepted_and_marked_late(
        app, client, login, user_id, monkeypatch):
    _set_now(monkeypatch, NOW)
    scene = _scene(app, user_id, due_at=DUE)
    monkeypatch.setattr(homework_api.practice, "grade", _accepted)

    login(STUDENT)
    response = client.post(
        f"/api/homework/{scene['homework_id']}/attempt",
        json={"question_id": scene["question_id"], "code": "print('3 2 1')"})
    assert response.status_code == 201
    body = response.get_json()
    assert body["attempt"]["status"] == "completed"
    assert body["attempt"]["tests_passed"] == 1
    assert body["attempt"]["tests_total"] == 1
    assert body["attempt"]["is_late"] is True
    assert body["attempt"]["late"] is True
    assert body["late"] is True
    assert body["attempt"]["attempted_at"] == NOW.isoformat()
    assert body["results"][0]["status"] == ACCEPTED

    with app.app_context():
        attempts = HomeworkAttempt.list_for_student_homework(
            scene["student_id"], scene["homework_id"])
        assert len(attempts) == 1
        assert attempts[0].is_late is True
        assert attempts[0].code == "print('3 2 1')"
        draft = HomeworkDraft.find_for(scene["homework_id"], scene["student_id"],
                                       scene["question_id"])
        assert draft.code == "print('3 2 1')"
        assert Submission.db().fetch_one("SELECT COUNT(*) AS n FROM submissions")["n"] == 0
        assert PracticeAttempt.list_for_student(scene["student_id"]) == []

    detail = client.get(f"/api/homework/{scene['homework_id']}").get_json()
    assert detail["questions"][0]["last_attempt"]["is_late"] is True
    assert detail["is_late"] is True


def test_attempt_before_the_due_date_is_not_marked_late(
        app, client, login, user_id, monkeypatch):
    _set_now(monkeypatch, NOW)
    scene = _scene(app, user_id, due_at=NOW + timedelta(hours=2))
    monkeypatch.setattr(homework_api.practice, "grade", _accepted)

    login(STUDENT)
    body = client.post(
        f"/api/homework/{scene['homework_id']}/attempt",
        json={"question_id": scene["question_id"], "code": "print('3 2 1')"}).get_json()
    assert body["attempt"]["is_late"] is False
    assert body["attempt"]["late"] is False
    assert body["late"] is False
    with app.app_context():
        attempts = HomeworkAttempt.list_for_student_homework(
            scene["student_id"], scene["homework_id"])
        assert attempts[0].is_late is False


def test_attempt_hides_hidden_test_output_and_saves_passed_counts(
        app, client, login, user_id, monkeypatch):
    _set_now(monkeypatch, NOW)
    scene = _scene(app, user_id, hidden=True)
    monkeypatch.setattr(homework_api.practice, "grade", lambda question, code: (
        Case.all_for_question(question.id),
        [TestRunResult(1, ACCEPTED, "out-1", "", 10, 1000, "tok-1"),
         TestRunResult(2, WRONG_ANSWER, "secret-hidden-output", "", 12, 1000, "tok-2")],
    ))

    login(STUDENT)
    response = client.post(
        f"/api/homework/{scene['homework_id']}/attempt",
        json={"question_id": scene["question_id"], "code": "print(1)"})
    assert response.status_code == 201
    body = response.get_json()
    assert body["attempt"]["tests_passed"] == 1
    assert body["attempt"]["tests_total"] == 2
    assert body["results"][0]["stdout"] == "out-1"
    assert body["results"][1]["is_hidden"] is True
    assert "stdout" not in body["results"][1]
    assert "secret-hidden-output" not in response.get_data(as_text=True)


def test_attempt_rejects_empty_code_without_running_and_unknown_question(
        app, client, login, user_id, monkeypatch):
    _set_now(monkeypatch, NOW)
    scene = _scene(app, user_id)
    called = {"n": 0}

    def fake_grade(*args, **kwargs):
        called["n"] += 1
        return [], []

    monkeypatch.setattr(homework_api.practice, "grade", fake_grade)
    login(STUDENT)
    url = f"/api/homework/{scene['homework_id']}/attempt"
    assert client.post(url, json={"code": "   "}).status_code == 400
    assert called["n"] == 0
    assert client.post(url, json={"question_id": 999999, "code": "print(1)"}).status_code == 404
    with app.app_context():
        assert HomeworkAttempt.list_for_student_homework(
            scene["student_id"], scene["homework_id"]) == []


def test_workspace_js_loads_homework_drafts_and_marks_late_attempts(client):
    js = client.get("/static/js/exam_workspace.js").get_data(as_text=True)
    assert "dataset.homeworkId" in js
    assert "/api/homework/" in js
    assert "/draft" in js
    assert "/attempt" in js
    assert "bootHomework" in js
    assert "is_late" in js
    assert "marked as late" in js

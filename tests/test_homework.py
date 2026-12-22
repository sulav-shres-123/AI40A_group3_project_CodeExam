<<<<<<< HEAD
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
=======
"""US-32 complete homework: class access, due date, saved work and late attempts."""
from datetime import datetime

from app.controllers.api import homework_api
from app.models.homework_assignment import HomeworkAssignment
from app.models.homework_snapshot import HomeworkSnapshot
from app.models.practice_attempt import PracticeAttempt
from app.models.question import Question
from app.models.school_class import SchoolClass
from app.models.test_case import TestCase as Case
from app.models.user import User
from app.services.sandbox import ACCEPTED, WRONG_ANSWER, TestRunResult
from tests.conftest import STUDENT, TEACHER


def _homework(app, user_id, due_at, *, in_class=True, with_tests=True):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        student_id = user_id(STUDENT)
        school_class = SchoolClass.create("CS201", "A", teacher_id)
        if in_class:
            school_class.add_student(student_id)
        question = Question.create(
            exam_id=None, author_id=teacher_id, title="Reverse a word",
            statement="Print the word reversed.", position=1, topic="Strings",
            difficulty="Easy", starter_code="print('')\n")
        if with_tests:
            Case.create(question.id, "abc\n", "cba\n", is_hidden=False)
            Case.create(question.id, "ab\n", "ba\n", is_hidden=True)
        homework = HomeworkAssignment.create(
            teacher_id, school_class.id, "Week 1 homework", due_at)
        homework.set_questions([question.id])
        return homework.id, question.id, school_class.id


def _results(tests, statuses):
    return [
        TestRunResult(test.id, status, f"out-{position}", "", 10, 1000, f"tok-{position}")
        for position, (test, status) in enumerate(zip(tests, statuses), start=1)
    ]


def _login_other_student(client, app):
    with app.app_context():
        User.create("Other Student", "other-student@test.local", "other-pass-1", "student")
    return client.post("/login", data={
        "email": "other-student@test.local", "password": "other-pass-1"})


def test_homework_page_shows_due_date_and_practice_editor(app, client, login, user_id,
                                                          monkeypatch):
    fixed = datetime(2026, 12, 20, 10, 0, 0)
    monkeypatch.setattr("app.services.clock.now", lambda: fixed)
    due = datetime(2026, 12, 19, 12, 0, 0)
    homework_id, question_id, _ = _homework(app, user_id, due)

    login(STUDENT)
    response = client.get(f"/homework/{homework_id}")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert 'data-mode="homework"' in page
    assert f'data-homework-id="{homework_id}"' in page
    assert f'data-question-id="{question_id}"' in page
    assert 'id="homeworkDue"' in page
    assert "2026-12-19 12:00 UTC" in page
    assert "Week 1 homework" in page
    assert 'id="submitAttempt"' in page
    assert "exam_workspace.js" in page
    assert "No timer" in page
    assert "Late submissions are accepted and marked as late" in page
    assert 'id="examTimer"' not in page


def test_homework_is_only_for_students_in_the_assigned_class(app, client, login, user_id):
    homework_id, question_id, _ = _homework(
        app, user_id, datetime(2026, 12, 25, 12, 0), in_class=False)

    login(STUDENT)
    assert client.get(f"/homework/{homework_id}").status_code == 403
    assert client.get(f"/api/homework/{homework_id}").status_code == 403
    assert client.post(f"/api/homework/{homework_id}/attempt",
                       json={"question_id": question_id, "code": "print(1)"}).status_code == 403

    _login_other_student(client, app)
    assert client.get(f"/homework/{homework_id}").status_code == 403
    assert client.get(f"/api/homework/{homework_id}").status_code == 403
    assert client.get("/api/homework").get_json()["homework"] == []

    login(TEACHER)
    assert client.get(f"/api/homework/{homework_id}").status_code == 403


def test_homework_page_and_api_are_missing_for_unknown_homework(app, client, login):
    login(STUDENT)
    assert client.get("/homework/999999").status_code == 404
    assert client.get("/api/homework/999999").status_code == 404
    assert client.post("/api/homework/999999/attempt",
                       json={"code": "print(1)"}).status_code == 404


def test_student_homework_page_requires_login(client):
    response = client.get("/homework/1")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_saved_work_is_restored_when_returning_to_homework(app, client, login, user_id):
    homework_id, question_id, _ = _homework(
        app, user_id, datetime(2026, 12, 25, 12, 0))
    login(STUDENT)

    first = client.get(f"/api/homework/{homework_id}").get_json()
    assert first["question"]["saved_code"] is None
    assert first["due_at"] == "2026-12-25T12:00:00"

    saved = client.put(
        f"/api/homework/{homework_id}/questions/{question_id}/code",
        json={"code": "print('my draft')\n"})
    assert saved.status_code == 201
    assert saved.get_json()["saved_at"]

    again = client.get(f"/api/homework/{homework_id}").get_json()
    assert again["saved_code"] == "print('my draft')\n"
    assert again["question"]["saved_code"] == "print('my draft')\n"

    with app.app_context():
        snapshot = HomeworkSnapshot.latest_for(homework_id, user_id(STUDENT), question_id)
        assert snapshot is not None
        assert snapshot.code == "print('my draft')\n"


def test_saving_empty_or_invalid_homework_work_is_rejected(app, client, login, user_id):
    homework_id, question_id, _ = _homework(
        app, user_id, datetime(2026, 12, 25, 12, 0))
    login(STUDENT)
    assert client.put(f"/api/homework/{homework_id}/questions/{question_id}/code",
                      json={"code": "   "}).status_code == 400
    assert client.put(f"/api/homework/{homework_id}/code",
                      json={"question_id": "not-a-number", "code": "print(1)"}
                      ).status_code == 400
    assert client.post(f"/api/homework/{homework_id}/quiz", json={}).status_code == 404


def test_late_attempt_is_accepted_and_marked_late(app, client, login, user_id, monkeypatch):
    fixed = datetime(2026, 12, 20, 10, 0, 0)
    monkeypatch.setattr("app.services.clock.now", lambda: fixed)
    due = datetime(2026, 12, 19, 12, 0, 0)
    homework_id, question_id, _ = _homework(app, user_id, due)

    def fake_grade(question, code):
        tests = Case.all_for_question(question.id)
        return tests, _results(tests, [ACCEPTED, WRONG_ANSWER])

    monkeypatch.setattr(homework_api.practice, "grade", fake_grade)
    login(STUDENT)
    response = client.post(f"/api/homework/{homework_id}/attempt",
                           json={"question_id": question_id, "code": "print('cba')"})
    assert response.status_code == 201
    body = response.get_json()
    assert body["late"] is True
    assert body["due_at"] == "2026-12-19T12:00:00"
    assert body["attempt"]["is_late"] is True
    assert body["attempt"]["late"] is True
    assert body["homework_id"] == homework_id
    assert body["attempt"]["attempted_at"] == "2026-12-20T10:00:00"
    assert body["attempt"]["tests_passed"] == 1
    assert body["results"][1]["is_hidden"] is True
    assert "out-2" not in response.get_data(as_text=True)

    with app.app_context():
        attempts = PracticeAttempt.list_for_homework(homework_id, user_id(STUDENT))
        assert len(attempts) == 1
        assert attempts[0].homework_id == homework_id
        assert attempts[0].is_late is True
        assert attempts[0].code == "print('cba')"
        snapshot = HomeworkSnapshot.latest_for(homework_id, user_id(STUDENT), question_id)
        assert snapshot.code == "print('cba')"

    history = client.get("/api/practice/history").get_json()["attempts"]
    assert history[0]["homework_id"] == homework_id
    assert history[0]["is_late"] is True


def test_on_time_attempt_is_not_marked_late(app, client, login, user_id, monkeypatch):
    fixed = datetime(2026, 12, 19, 10, 0, 0)
    monkeypatch.setattr("app.services.clock.now", lambda: fixed)
    due = datetime(2026, 12, 19, 12, 0, 0)
    homework_id, question_id, _ = _homework(app, user_id, due)

    def fake_grade(question, code):
        tests = Case.all_for_question(question.id)
        return tests, _results(tests, [ACCEPTED, ACCEPTED])

    monkeypatch.setattr(homework_api.practice, "grade", fake_grade)
    login(STUDENT)
    response = client.post(f"/api/homework/{homework_id}/attempt",
                           json={"question_id": question_id, "code": "print('cba')"})
    assert response.status_code == 201
    assert response.get_json()["late"] is False
    assert response.get_json()["attempt"]["is_late"] is False
    with app.app_context():
        attempt = PracticeAttempt.latest_for_homework(
            homework_id, user_id(STUDENT), question_id)
        assert attempt.is_late is False


def test_homework_attempt_validation_rejects_empty_code_and_unknown_question(
        app, client, login, user_id, monkeypatch):
    homework_id, question_id, _ = _homework(
        app, user_id, datetime(2026, 12, 25, 12, 0))
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36
    called = {"n": 0}

    def fake_grade(*args, **kwargs):
        called["n"] += 1
        return [], []

    monkeypatch.setattr(homework_api.practice, "grade", fake_grade)
    login(STUDENT)
<<<<<<< HEAD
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
=======
    assert client.post(f"/api/homework/{homework_id}/attempt",
                       json={"question_id": question_id, "code": "  "}).status_code == 400
    assert client.post(f"/api/homework/{homework_id}/attempt",
                       json={"question_id": 999999, "code": "print(1)"}).status_code == 404
    assert called["n"] == 0


def test_student_practice_page_lists_assigned_homework(app, client, login, user_id):
    homework_id, _, _ = _homework(app, user_id, datetime(2026, 12, 25, 12, 0))
    login(STUDENT)
    page = client.get("/student/practice").get_data(as_text=True)
    assert "Assigned homework" in page
    assert "Week 1 homework" in page
    assert f'href="/homework/{homework_id}"' in page
    assert "2026-12-25 12:00 UTC" in page

    listed = client.get("/api/homework").get_json()["homework"]
    assert [item["id"] for item in listed] == [homework_id]
    assert listed[0]["question_count"] == 1


def test_teacher_can_assign_homework_and_validation_is_enforced(app, client, login, user_id):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        school_class = SchoolClass.create("CS202", "B", teacher_id)
        question = Question.create(
            exam_id=None, author_id=teacher_id, title="Sum two",
            statement="Print the sum.", position=1)
        class_id, question_id = school_class.id, question.id

    login(STUDENT)
    assert client.post("/api/teacher/homework", json={}).status_code == 403

    login(TEACHER)
    bad = client.post("/api/teacher/homework", json={
        "title": "", "class_id": class_id, "due_at": "not-a-date", "question_ids": []})
    assert bad.status_code == 400
    fields = bad.get_json()["fields"]
    assert {"title", "due_at", "question_ids"} <= set(fields)

    created = client.post("/api/teacher/homework", json={
        "title": "Week 2", "class_id": class_id,
        "due_at": "2026-12-25T12:00:00Z", "question_ids": [question_id]})
    assert created.status_code == 201
    body = created.get_json()
    assert body["title"] == "Week 2"
    assert body["question_ids"] == [question_id]
    assert body["due_at"] == "2026-12-25T12:00:00"
    assert client.get("/api/teacher/homework").get_json()["homework"][0]["id"] == body["id"]
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36

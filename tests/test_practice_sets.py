"""Teacher-created practice sets: ordered multi-question bundles for the workspace."""
from app.controllers.api import practice_api
from app.models.exam import Exam
from app.models.practice_attempt import PracticeAttempt
from app.models.practice_set import PracticeSet
from app.models.question import Question
from app.models.school_class import SchoolClass
from app.models.test_case import TestCase as Case
from app.models.user import User
from app.services.sandbox import ACCEPTED, TestRunResult
from tests.conftest import STUDENT, TEACHER


def _question(teacher_id, title, position=1, topic="Arrays", difficulty="Easy"):
    return Question.create(
        exam_id=None, author_id=teacher_id, title=title, position=position,
        statement="Solve " + title + ".", topic=topic, difficulty=difficulty,
        starter_code="def solve():\n    pass\n")


def _set_payload(question_ids, **overrides):
    body = {"title": "Set 1", "question_ids": question_ids}
    body.update(overrides)
    return body


def test_teacher_practice_sets_require_a_teacher(client, login):
    assert client.get("/api/teacher/practice/sets").status_code == 401
    assert client.post("/api/teacher/practice/sets",
                       json=_set_payload([1])).status_code == 401
    login(STUDENT)
    assert client.get("/api/teacher/practice/sets").status_code == 403
    assert client.post("/api/teacher/practice/sets",
                       json=_set_payload([1])).status_code == 403


def test_teacher_creates_practice_sets_with_multiple_ordered_questions(
        app, client, login, user_id):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        first = _question(teacher_id, "Two Sum", position=1)
        second = _question(teacher_id, "Reverse String", position=2, topic="Strings")
        third = _question(teacher_id, "Climbing Stairs", position=3, topic="DP")
        first_id, second_id, third_id = first.id, second.id, third.id

    login(TEACHER)
    response = client.post("/api/teacher/practice/sets",
                           json=_set_payload([third_id, first_id, second_id],
                                             title="Set 1"))
    assert response.status_code == 201
    created = response.get_json()
    assert created["title"] == "Set 1"
    assert created["question_ids"] == [third_id, first_id, second_id]

    response = client.post("/api/teacher/practice/sets",
                           json=_set_payload([second_id, third_id], title="Set 2"))
    assert response.status_code == 201
    second_set = response.get_json()

    listed = client.get("/api/teacher/practice/sets").get_json()["sets"]
    assert [item["title"] for item in listed] == ["Set 2", "Set 1"]
    set_one = next(item for item in listed if item["title"] == "Set 1")
    assert set_one["question_count"] == 3
    assert [q["id"] for q in set_one["questions"]] == [third_id, first_id, second_id]
    assert [q["title"] for q in set_one["questions"]] == [
        "Climbing Stairs", "Two Sum", "Reverse String"]
    assert second_set["question_ids"] == [second_id, third_id]

    with app.app_context():
        assert PracticeSet.count_where(teacher_id=user_id(TEACHER)) == 2


def test_teacher_assigns_a_practice_set_to_one_of_their_classes(
        app, client, login, user_id):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        question = _question(teacher_id, "Add Two Numbers")
        school_class = SchoolClass.create("CS201", "A", teacher_id)
        question_id, class_id = question.id, school_class.id

    login(TEACHER)
    response = client.post("/api/teacher/practice/sets", json=_set_payload(
        [question_id], title="Class set", class_id=class_id))
    assert response.status_code == 201
    created = response.get_json()
    assert created["class_id"] == class_id

    listed = client.get("/api/teacher/practice/sets").get_json()["sets"]
    assert listed[0]["class_name"] == "CS201 - A"


def test_create_practice_set_validates_fields(app, client, login, user_id):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        question = _question(teacher_id, "Valid question")
        question_id = question.id
        exam = Exam.create(teacher_id, "Midterm", 60)
        exam_question = Question.create(
            exam_id=exam.id, author_id=teacher_id, title="Exam question",
            statement="Belongs to an exam.", position=1)

    login(TEACHER)
    cases = [
        ({"question_ids": [question_id]}, "title"),
        (_set_payload([question_id], title="   "), "title"),
        (_set_payload([question_id], title="x" * 256), "title"),
        (_set_payload([]), "question_ids"),
        ({"title": "No questions"}, "question_ids"),
        (_set_payload(["1"]), "question_ids"),
        (_set_payload([999999]), "question_ids"),
        (_set_payload([exam_question.id]), "question_ids"),
        (_set_payload([question_id], class_id="3"), "class_id"),
        (_set_payload([question_id], class_id=999999), "class_id"),
    ]
    for payload, field in cases:
        response = client.post("/api/teacher/practice/sets", json=payload)
        assert response.status_code == 400
        assert field in response.get_json()["fields"]

    with app.app_context():
        assert PracticeSet.count_where() == 0


def test_teacher_cannot_assign_a_set_to_another_teachers_class(
        app, client, login, user_id):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        other = User.create("Other Teacher", "other@test.local", "other-pass-1", "teacher")
        other_class = SchoolClass.create("CS999", "B", other.id)
        question = _question(teacher_id, "Valid question")
        question_id, other_class_id = question.id, other_class.id

    login(TEACHER)
    response = client.post("/api/teacher/practice/sets", json=_set_payload(
        [question_id], class_id=other_class_id))
    assert response.status_code == 400
    assert "class_id" in response.get_json()["fields"]

    with app.app_context():
        assert PracticeSet.count_where() == 0


def test_student_practice_sets_apis_are_students_only(app, client, login, user_id):
    with app.app_context():
        practice_set = PracticeSet.create(user_id(TEACHER), "Global set")
    assert client.get("/api/practice/sets").status_code == 401
    assert client.get(f"/api/practice/sets/{practice_set.id}").status_code == 401
    login(TEACHER)
    assert client.get("/api/practice/sets").status_code == 403
    assert client.get(f"/api/practice/sets/{practice_set.id}").status_code == 403


def test_students_list_global_and_class_practice_sets_with_progress(
        app, client, login, user_id):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        student_id = user_id(STUDENT)
        first = _question(teacher_id, "Two Sum", position=1)
        second = _question(teacher_id, "Reverse String", position=2, topic="Strings")
        class_a = SchoolClass.create("CS201", "A", teacher_id)
        class_a.add_student(student_id)
        class_b = SchoolClass.create("CS202", "B", teacher_id)

        global_set = PracticeSet.create(teacher_id, "Global set")
        global_set.set_questions([second.id, first.id])
        class_set = PracticeSet.create(teacher_id, "Class set", class_a.id)
        class_set.set_questions([first.id])
        hidden_set = PracticeSet.create(teacher_id, "Other class set", class_b.id)
        hidden_set.set_questions([second.id])
        PracticeAttempt.create(student_id, first.id, "print(1)", "completed", 1, 1)

        first_id, second_id = first.id, second.id
        global_id, class_id, hidden_id = global_set.id, class_set.id, hidden_set.id

    login(STUDENT)
    response = client.get("/api/practice/sets")
    assert response.status_code == 200
    listed = response.get_json()["sets"]
    assert [item["id"] for item in listed] == [global_id, class_id]
    global_body = next(item for item in listed if item["id"] == global_id)
    assert global_body["question_count"] == 2
    assert global_body["completed_count"] == 1
    assert [q["id"] for q in global_body["questions"]] == [second_id, first_id]
    assert [q["completed"] for q in global_body["questions"]] == [False, True]

    detail = client.get(f"/api/practice/sets/{global_id}").get_json()
    assert detail["title"] == "Global set"
    assert detail["question_count"] == 2
    assert [q["number"] for q in detail["questions"]] == [1, 2]
    assert [q["id"] for q in detail["questions"]] == [second_id, first_id]
    assert [q["completed"] for q in detail["questions"]] == [False, True]
    assert detail["question"]["id"] == second_id
    assert detail["questions"][0]["topic"] == "Strings"

    assert client.get(f"/api/practice/sets/{class_id}").status_code == 200
    assert client.get(f"/api/practice/sets/{hidden_id}").status_code == 403
    assert client.get("/api/practice/sets/999999").status_code == 404


def test_practice_set_detail_never_leaks_hidden_tests(app, client, login, user_id):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        question = _question(teacher_id, "Visible and hidden")
        Case.create(question.id, "1 2\n", "3\n", is_hidden=False)
        Case.create(question.id, "9 9\n", "SECRET\n", is_hidden=True)
        practice_set = PracticeSet.create(teacher_id, "Tests set")
        practice_set.set_questions([question.id])
        set_id = practice_set.id

    login(STUDENT)
    response = client.get(f"/api/practice/sets/{set_id}")
    assert response.status_code == 200
    body = response.get_json()
    assert body["questions"][0]["hidden_test_count"] == 1
    assert body["questions"][0]["sample_tests"][0]["stdin"] == "1 2\n"
    assert "SECRET" not in response.get_data(as_text=True)


def test_practice_set_attempt_marks_question_completed(
        app, client, login, user_id, monkeypatch):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        question = _question(teacher_id, "Add two numbers")
        Case.create(question.id, "2 3\n", "5\n", is_hidden=False)
        Case.create(question.id, "4 4\n", "8\n", is_hidden=True)
        practice_set = PracticeSet.create(teacher_id, "Attempt set")
        practice_set.set_questions([question.id])
        question_id, set_id = question.id, practice_set.id

    def fake_grade(question, code):
        tests = Case.all_for_question(question.id)
        return tests, [TestRunResult(test.id, ACCEPTED, "5\n", "", 5, 100, "tok")
                       for test in tests]

    monkeypatch.setattr(practice_api.practice, "grade", fake_grade)
    login(STUDENT)
    response = client.post(f"/api/practice/questions/{question_id}/attempts",
                           json={"code": "print(5)"})
    assert response.status_code == 201
    assert response.get_json()["attempt"]["tests_passed"] == 2

    detail = client.get(f"/api/practice/sets/{set_id}").get_json()
    assert detail["questions"][0]["completed"] is True


def test_student_opens_practice_set_in_full_multi_question_workspace(
        app, client, login, user_id):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        student_id = user_id(STUDENT)
        first = _question(teacher_id, "Two Sum", position=1)
        second = _question(teacher_id, "Reverse String", position=2, topic="Strings")
        school_class = SchoolClass.create("CS201", "A", teacher_id)
        school_class.add_student(student_id)
        practice_set = PracticeSet.create(teacher_id, "Week 1 set", school_class.id)
        practice_set.set_questions([second.id, first.id])
        first_id, second_id, set_id = first.id, second.id, practice_set.id

    login(STUDENT)
    response = client.get(f"/practice/sets/{set_id}")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert 'data-mode="practice_set"' in page
    assert f'data-practice-set-id="{set_id}"' in page
    assert f'data-question-id="{second_id}"' in page
    assert 'id="questionList"' in page
    assert 'id="questionIndex"' in page
    assert 'id="questionFilter"' in page
    assert 'id="questionCount"' in page
    assert 'data-question-nav="prev"' in page
    assert 'data-question-nav="next"' in page
    assert 'id="editorNavLabel"' in page
    assert "Practice set" in page
    assert "Week 1 set" in page
    assert "exam_workspace.js" in page
    assert "exam_workspace_gui.js" in page
    assert 'id="examTimer"' not in page
    assert first_id != second_id


def test_practice_set_workspace_access_and_missing_sets(app, client, login, user_id):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        question = _question(teacher_id, "Locked question")
        other_class = SchoolClass.create("CS202", "B", teacher_id)
        practice_set = PracticeSet.create(teacher_id, "Locked set", other_class.id)
        practice_set.set_questions([question.id])
        set_id = practice_set.id

    anonymous = client.get(f"/practice/sets/{set_id}")
    assert anonymous.status_code == 302
    assert "/login" in anonymous.headers["Location"]
    login(STUDENT)
    assert client.get(f"/practice/sets/{set_id}").status_code == 403
    assert client.get("/practice/sets/999999").status_code == 404
    login(TEACHER)
    assert client.get(f"/practice/sets/{set_id}").status_code == 403


def test_student_pages_show_practice_sets(app, client, login, user_id):
    with app.app_context():
        teacher_id = user_id(TEACHER)
        question = _question(teacher_id, "Add Two Numbers")
        practice_set = PracticeSet.create(teacher_id, "Starter set")
        practice_set.set_questions([question.id])
        set_id = practice_set.id

    login(STUDENT)
    bank = client.get("/practice")
    assert bank.status_code == 200
    bank_page = bank.get_data(as_text=True)
    assert 'id="practiceSetsSection"' in bank_page
    assert 'id="practiceSetsList"' in bank_page
    assert "/api/practice/sets" in client.get("/static/js/practice_bank.js").get_data(as_text=True)

    overview = client.get("/student/practice")
    assert overview.status_code == 200
    overview_page = overview.get_data(as_text=True)
    assert "Starter set" in overview_page
    assert f'href="/practice/sets/{set_id}"' in overview_page


def test_teacher_practice_page_has_sets_builder(client, login):
    login(TEACHER)
    page = client.get("/teacher/practice").get_data(as_text=True)
    assert 'id="practiceSetForm"' in page
    assert 'id="practiceSetPicker"' in page
    assert 'id="practiceSetChosen"' in page
    assert 'id="practiceSetList"' in page

    js = client.get("/static/js/teacher_practice.js").get_data(as_text=True)
    assert "/api/teacher/practice/sets" in js
    assert "/api/classes" in js
    assert "practiceSetForm" in js
    assert "X-CSRFToken" in js

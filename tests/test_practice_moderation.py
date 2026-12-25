"""US-60/61: students author practice questions; teachers moderate them before publishing."""
from app.models.question import Question
from app.models.school_class import SchoolClass
from app.models.test_case import TestCase as QuestionTestCase
from app.models.user import User
from tests.conftest import STUDENT, TEACHER


def _enroll(app, teacher_id, student_id, name="CS200", section="A"):
    with app.app_context():
        school_class = SchoolClass.create(name, section, teacher_id)
        school_class.add_student(student_id)
        return school_class.id


def _submission(**overrides):
    payload = {
        "title": "Reverse a string",
        "topic": "Strings",
        "difficulty": "Easy",
        "statement": "Print the input reversed.",
        "starter_code": "def solve():\n    pass\n",
        "test_stdin": ["abc\n"],
        "test_expected": ["cba\n"],
    }
    payload.update(overrides)
    return payload


def _only_pending(app):
    with app.app_context():
        return Question.list_authored_by_student(
            User.find_by_email(STUDENT["email"]).id)[0]


def test_student_submission_is_saved_as_pending_with_tests(app, client, login, user_id):
    login(STUDENT)
    response = client.post("/practice/new", data=_submission())
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/practice/new")

    with app.app_context():
        questions = Question.list_authored_by_student(user_id(STUDENT))
        assert len(questions) == 1
        question = questions[0]
        assert question.exam_id is None
        assert question.source == "student"
        assert question.moderation_status == "pending"
        assert question.approved_at is None
        tests = QuestionTestCase.all_for_question(question.id)
        assert len(tests) == 1
        assert tests[0].stdin == "abc\n"
        assert tests[0].expected_stdout == "cba\n"

    page = client.get("/practice/new").get_data(as_text=True)
    assert "Reverse a string" in page
    assert "Pending" in page


def test_student_submission_requires_title_statement_and_a_test_case(app, client, login):
    login(STUDENT)
    cases = [
        _submission(title=""),
        _submission(statement=""),
        {key: value for key, value in _submission().items()
         if key not in ("test_stdin", "test_expected")},
        _submission(test_stdin=[""], test_expected=[""]),
    ]
    for payload in cases:
        response = client.post("/practice/new", data=payload)
        assert response.status_code == 400
    with app.app_context():
        assert Question.list_authored_by_student(
            User.find_by_email(STUDENT["email"]).id) == []


def test_pending_question_is_hidden_from_classmates_until_approved(
        app, client, login, user_id, make_user):
    _enroll(app, user_id(TEACHER), user_id(STUDENT))
    classmate_id = make_user("student")
    with app.app_context():
        SchoolClass.list_for_teacher(user_id(TEACHER))[0].add_student(classmate_id)

    login(STUDENT)
    client.post("/practice/new", data=_submission())
    with app.app_context():
        question = _only_pending(app)

    login({"name": "Classmate", "email": "extra1-student@test.local",
           "password": "extra-pass-1"})
    assert client.get("/api/practice/questions").get_json()["questions"] == []
    assert client.get(f"/api/practice/questions/{question.id}").status_code == 404
    assert client.get(f"/practice/{question.id}").status_code == 404

    login(TEACHER)
    response = client.post(f"/teacher/practice/moderation/{question.id}",
                           data={"action": "approve", "title": question.title,
                                 "statement": question.statement,
                                 "starter_code": question.starter_code,
                                 "test_stdin": ["abc\n"], "test_expected": ["cba\n"]})
    assert response.status_code == 302

    with app.app_context():
        approved = Question.find_by_id(question.id)
        assert approved.moderation_status == "approved"
        assert approved.approved_at is not None

    login({"name": "Classmate", "email": "extra1-student@test.local",
           "password": "extra-pass-1"})
    bank = client.get("/api/practice/questions").get_json()["questions"]
    assert [q["id"] for q in bank] == [question.id]
    assert client.get(f"/practice/{question.id}").status_code == 200


def test_moderation_queue_only_lists_students_in_the_teachers_classes(
        app, client, login, user_id, make_user):
    _enroll(app, user_id(TEACHER), user_id(STUDENT))
    login(STUDENT)
    client.post("/practice/new", data=_submission(title="My pending question"))
    with app.app_context():
        question = _only_pending(app)

    login(TEACHER)
    page = client.get("/teacher/practice/moderation").get_data(as_text=True)
    assert "My pending question" in page
    assert "Test Student" in page
    assert 'name="action" value="approve"' in page
    assert 'name="action" value="reject"' in page

    with app.app_context():
        other_teacher = User.create("Other Teacher", "other@test.local",
                                    "other-pass-1", "teacher")
        other_teacher_id = other_teacher.id
    login({"name": "Other Teacher", "email": "other@test.local",
           "password": "other-pass-1"})
    assert "My pending question" not in client.get(
        "/teacher/practice/moderation").get_data(as_text=True)
    response = client.post(f"/teacher/practice/moderation/{question.id}",
                           data={"action": "approve", "title": "Stolen",
                                 "statement": "Stolen", "test_stdin": ["x"],
                                 "test_expected": ["y"]})
    assert response.status_code == 403

    with app.app_context():
        assert Question.find_by_id(question.id).moderation_status == "pending"
        assert Question.find_by_id(question.id).author_id == user_id(STUDENT)


def test_teacher_edits_and_approves_then_question_is_published(app, client, login, user_id):
    _enroll(app, user_id(TEACHER), user_id(STUDENT))
    login(STUDENT)
    client.post("/practice/new", data=_submission())
    with app.app_context():
        question_id = _only_pending(app).id

    login(TEACHER)
    response = client.post(f"/teacher/practice/moderation/{question_id}", data={
        "action": "approve",
        "title": "Reverse a string (edited)",
        "statement": "Read a string and print it backwards.",
        "starter_code": "s = input()\n",
        "test_stdin": ["abc\n", "xy\n"],
        "test_expected": ["cba\n", "yx\n"],
        "test_is_hidden": ["0", "0", "1"],
    })
    assert response.status_code == 302

    with app.app_context():
        question = Question.find_by_id(question_id)
        assert question.title == "Reverse a string (edited)"
        assert question.statement == "Read a string and print it backwards."
        assert question.moderation_status == "approved"
        assert question.approved_at is not None
        assert question.rejection_reason is None
        tests = QuestionTestCase.all_for_question(question_id)
        assert [(t.stdin, t.expected_stdout, t.is_hidden) for t in tests] == [
            ("abc\n", "cba\n", False), ("xy\n", "yx\n", True)]

    bank = client.get("/api/practice/questions").get_json()
    # login as student to read the bank
    login(STUDENT)
    bank = client.get("/api/practice/questions").get_json()["questions"]
    assert [q["title"] for q in bank] == ["Reverse a string (edited)"]


def test_teacher_can_save_edits_while_question_stays_pending(app, client, login, user_id):
    _enroll(app, user_id(TEACHER), user_id(STUDENT))
    login(STUDENT)
    client.post("/practice/new", data=_submission())
    with app.app_context():
        question_id = _only_pending(app).id

    login(TEACHER)
    response = client.post(f"/teacher/practice/moderation/{question_id}", data={
        "action": "save",
        "title": "Reverse a string",
        "statement": "Updated statement.",
        "starter_code": "",
        "test_stdin": ["hello\n"],
        "test_expected": ["olleh\n"],
    })
    assert response.status_code == 302
    with app.app_context():
        question = Question.find_by_id(question_id)
        assert question.statement == "Updated statement."
        assert question.moderation_status == "pending"
        assert question.approved_at is None
        tests = QuestionTestCase.all_for_question(question_id)
        assert [(t.stdin, t.expected_stdout) for t in tests] == [("hello\n", "olleh\n")]


def test_reject_requires_a_reason_and_author_sees_it(app, client, login, user_id, make_user):
    _enroll(app, user_id(TEACHER), user_id(STUDENT))
    login(STUDENT)
    client.post("/practice/new", data=_submission())
    with app.app_context():
        question_id = _only_pending(app).id

    login(TEACHER)
    response = client.post(f"/teacher/practice/moderation/{question_id}",
                           data={"action": "reject", "rejection_reason": "   "})
    assert response.status_code == 400
    assert "Give a short reason" in response.get_data(as_text=True)
    with app.app_context():
        question = Question.find_by_id(question_id)
        assert question.moderation_status == "pending"
        assert question.rejection_reason is None

    response = client.post(f"/teacher/practice/moderation/{question_id}",
                           data={"action": "reject",
                                 "rejection_reason": "Expected output is wrong."})
    assert response.status_code == 302
    with app.app_context():
        question = Question.find_by_id(question_id)
        assert question.moderation_status == "rejected"
        assert question.rejection_reason == "Expected output is wrong."
        assert question.approved_at is None

    login(STUDENT)
    page = client.get("/practice/new").get_data(as_text=True)
    assert "Rejected" in page
    assert "Expected output is wrong." in page
    assert client.get("/api/practice/questions").get_json()["questions"] == []


def test_moderation_pages_are_role_checked(client, login):
    response = client.get("/practice/new")
    assert response.status_code == 302 and "/login" in response.headers["Location"]
    response = client.get("/teacher/practice/moderation")
    assert response.status_code == 302 and "/login" in response.headers["Location"]

    login(TEACHER)
    assert client.get("/practice/new").status_code == 403
    login(STUDENT)
    assert client.get("/teacher/practice/moderation").status_code == 403
    page = client.get("/practice/new")
    assert page.status_code == 200
    text = page.get_data(as_text=True)
    assert 'id="practiceAuthorForm"' in text
    assert "test_rows.js" in text
    assert "/practice/new" in client.get("/practice").get_data(as_text=True)


def test_moderation_queue_ignores_questions_from_other_classes(app, client, login, user_id):
    _enroll(app, user_id(TEACHER), user_id(STUDENT))
    with app.app_context():
        other_teacher = User.create("Other Teacher", "other@test.local",
                                    "other-pass-1", "teacher")
        other_class = SchoolClass.create("CS300", "B", other_teacher.id)
        other_student = User.create("Other Student", "otherstudent@test.local",
                                    "otherstudent-pass-1", "student")
        other_class.add_student(other_student.id)
    login({"name": "Other Student", "email": "otherstudent@test.local",
           "password": "otherstudent-pass-1"})
    client.post("/practice/new", data=_submission(title="Not for this teacher"))

    login(TEACHER)
    assert "Not for this teacher" not in client.get(
        "/teacher/practice/moderation").get_data(as_text=True)
    login({"name": "Other Teacher", "email": "other@test.local",
           "password": "other-pass-1"})
    assert "Not for this teacher" in client.get(
        "/teacher/practice/moderation").get_data(as_text=True)


# ---------- #54, #64, #65: topic and difficulty, checking the tests, inline reason, history ----------

def test_teacher_sets_topic_and_difficulty_and_sees_the_reviewed_list(app, client, login,
                                                                      user_id):
    _enroll(app, user_id(TEACHER), user_id(STUDENT))
    login(STUDENT)
    client.post("/practice/new", data=_submission())
    question_id = _only_pending(app).id

    login(TEACHER)
    page = client.get("/teacher/practice/moderation").get_data(as_text=True)
    assert f'id="modTopic{question_id}"' in page and f'id="modLevel{question_id}"' in page
    assert "Already reviewed" not in page

    client.post(f"/teacher/practice/moderation/{question_id}", data={
        "action": "approve", "title": "Reverse a string", "topic": "Loops",
        "difficulty": "Hard", "statement": "Print it reversed.", "starter_code": "",
        "test_stdin": ["abc\n"], "test_expected": ["cba\n"], "test_is_hidden": ["0"]})
    with app.app_context():
        question = Question.find_by_id(question_id)
        assert (question.topic, question.difficulty) == ("Loops", "Hard")
    page = client.get("/teacher/practice/moderation").get_data(as_text=True)
    assert "Already reviewed" in page and "Reverse a string" in page and "Published" in page


def test_reject_without_reason_marks_the_reason_box(app, client, login, user_id):
    _enroll(app, user_id(TEACHER), user_id(STUDENT))
    login(STUDENT)
    client.post("/practice/new", data=_submission())
    question_id = _only_pending(app).id
    login(TEACHER)
    response = client.post(f"/teacher/practice/moderation/{question_id}",
                           data={"action": "reject", "rejection_reason": ""})
    page = response.get_data(as_text=True)
    assert response.status_code == 400
    assert f'id="modReasonErr{question_id}"' in page and 'aria-invalid="true"' in page
    assert 'id="moderationError"' not in page        # not only a banner at the top


def test_teacher_runs_an_answer_against_the_edited_tests(app, client, login, user_id,
                                                         monkeypatch):
    from app.services.sandbox import ACCEPTED, WRONG_ANSWER, TestRunResult

    _enroll(app, user_id(TEACHER), user_id(STUDENT))
    login(STUDENT)
    client.post("/practice/new", data=_submission())
    question_id = _only_pending(app).id
    seen = {}

    def fake_run(code, cases, **kwargs):
        seen["code"], seen["stdin"] = code, [case.stdin for case in cases]
        return [TestRunResult(case.id, status, "out", "", 5, 100, None)
                for case, status in zip(cases, [ACCEPTED, WRONG_ANSWER])]

    monkeypatch.setattr("app.services.sandbox.run_tests", fake_run)
    login(TEACHER)
    response = client.post(f"/teacher/practice/moderation/{question_id}", data={
        "action": "check", "title": "Reverse a string", "statement": "x", "starter_code": "",
        "reference_code": "print(input()[::-1])",
        "test_stdin": ["abc\n", "xy\n"], "test_expected": ["cba\n", "yx\n"],
        "test_is_hidden": ["0", "0", "1"]})
    page = response.get_data(as_text=True)
    assert response.status_code == 200
    assert seen == {"code": "print(input()[::-1])", "stdin": ["abc\n", "xy\n"]}
    assert "1 of 2 tests passed." in page and "Wrong Answer" in page
    with app.app_context():       # nothing saved by a check
        assert QuestionTestCase.all_for_question(question_id)[0].stdin == "abc\n"
        assert len(QuestionTestCase.all_for_question(question_id)) == 1
        assert Question.find_by_id(question_id).moderation_status == "pending"

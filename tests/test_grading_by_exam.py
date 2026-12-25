"""Grading by exam (US-23/24): the teacher picks an exam, then checks one student's whole
attempt at a time, question after question, and steps on to the next student."""
from decimal import Decimal

from app.models.grade_override import GradeOverride
from app.models.submission import Submission
from tests.conftest import STUDENT, TEACHER
from tests.test_results import create_students, seed_exam


def attempt_url(session_id):
    return f"/teacher/grading/sessions/{session_id}"


def session_of(world, student_index):
    return world["submissions"][(student_index, 0)].session_id


def test_grading_lists_the_students_of_the_chosen_exam(app, client, login, user_id):
    teacher = user_id(TEACHER)
    first = seed_exam(app, teacher, create_students(app, 2), title="Midterm")
    second = seed_exam(app, teacher, create_students(app, 1, start=3), title="Final",
                       section="B")

    login(TEACHER)
    page = client.get(f"/teacher/grading?exam_id={first['exam']}").get_data(as_text=True)
    assert "Student 01" in page and "Student 02" in page
    assert "Student 03" not in page                      # took the other exam
    assert f'href="{attempt_url(session_of(first, 0))}"' in page
    assert f'<option value="{second["exam"]}"' in page   # the other exam can be chosen
    assert "Start checking" in page


def test_grading_refuses_an_exam_the_teacher_does_not_own(app, client, login, make_user):
    other = make_user("teacher")
    world = seed_exam(app, other, create_students(app, 1))

    login(TEACHER)
    assert client.get(f"/teacher/grading?exam_id={world['exam']}").status_code == 404
    assert client.get(attempt_url(session_of(world, 0))).status_code == 403


def test_a_student_cannot_open_the_grading_view(app, client, login, user_id):
    world = seed_exam(app, user_id(TEACHER), [user_id(STUDENT)])
    login(STUDENT)
    assert client.get(attempt_url(session_of(world, 0))).status_code == 403


def test_the_attempt_shows_every_question_in_order_and_steps_between_students(
        app, client, login, user_id):
    world = seed_exam(app, user_id(TEACHER), create_students(app, 3), question_count=3)

    login(TEACHER)
    page = client.get(attempt_url(session_of(world, 1))).get_data(as_text=True)
    positions = [page.index(f'id="q{number}"') for number in (1, 2, 3)]
    assert positions == sorted(positions)
    assert "Student 2 of 3" in page
    assert f'href="{attempt_url(session_of(world, 0))}" rel="prev"' in page
    assert f'href="{attempt_url(session_of(world, 2))}" rel="next"' in page
    for question_index in range(3):
        submission = world["submissions"][(1, question_index)]
        assert f"print({1 + question_index})" in page        # that student's own code
        assert f'action="/teacher/submissions/{submission.id}/override"' in page


def test_an_override_from_the_attempt_returns_to_that_question(
        app, client, login, user_id, audit_rows):
    world = seed_exam(app, user_id(TEACHER), [user_id(STUDENT)], question_count=2)
    submission = world["submissions"][(0, 1)]

    login(TEACHER)
    response = client.post(f"/teacher/submissions/{submission.id}/override",
                           data={"manual_score": "7.5", "comment": "", "return_to": "attempt"})
    assert response.status_code == 302
    assert response.headers["Location"].endswith(attempt_url(submission.session_id) + "#q2")
    with app.app_context():
        assert GradeOverride.find_for_submission(submission.id).manual_score == Decimal("7.50")
        assert Submission.find_by_id(submission.id).auto_score == Decimal("5.00")   # kept
    assert audit_rows()[-1]["action"] == "grade_override"


def test_a_rejected_override_shows_its_error_on_the_attempt(app, client, login, user_id):
    world = seed_exam(app, user_id(TEACHER), [user_id(STUDENT)], question_count=2)
    submission = world["submissions"][(0, 0)]

    login(TEACHER)
    response = client.post(f"/teacher/submissions/{submission.id}/override",
                           data={"manual_score": "99", "comment": "", "return_to": "attempt"})
    assert response.status_code == 400
    page = response.get_data(as_text=True)
    assert "Manual score must be between 0 and 10.00." in page
    assert 'id="attemptRoot"' in page
    assert 'value="99"' in page


def test_answers_still_grading_are_never_shown_as_zero(app, client, login, user_id):
    world = seed_exam(app, user_id(TEACHER), [user_id(STUDENT)], question_count=2)
    with app.app_context():
        for submission in world["submissions"].values():
            Submission.find_by_id(submission.id).save(status="queued", auto_score=None)

    login(TEACHER)
    listing = client.get("/teacher/grading").get_data(as_text=True)
    attempt = client.get(attempt_url(session_of(world, 0))).get_data(as_text=True)
    for page in (listing, attempt):
        assert "Waiting" in page
        assert "0 / 20" not in page
    assert "0 / 10" not in attempt

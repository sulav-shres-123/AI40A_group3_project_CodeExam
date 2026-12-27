"""Submission review details for teachers: numbered code, test data and history (US-23)."""
from app.database import get_db
from app.models.submission import Submission
from app.models.submission_result import SubmissionResult
from app.models.test_case import TestCase as CaseRow
from app.services import sandbox
from tests.conftest import TEACHER
from tests.test_results import NOW, create_students, review_url, seed_exam


def test_review_shows_numbered_code_and_per_test_details(app, client, login, user_id):
    teacher = user_id(TEACHER)
    world = seed_exam(app, teacher, create_students(app, 1), with_test_result=True)
    submission = world["submissions"][(0, 0)]
    with app.app_context():
        result = SubmissionResult.for_submission(submission.id)[0]
        test_case = CaseRow.find_by_id(result.test_case_id)
        test_case.update(stdin="MARKER_INPUT", expected_stdout="MARKER_EXPECTED",
                         is_hidden=True)
        with get_db().transaction():
            get_db().execute(
                """UPDATE submission_results
                   SET is_hidden = %s, status = %s, stdout = %s, stderr = %s,
                       time_ms = %s, memory_kb = %s
                   WHERE id = %s""",
                (1, sandbox.WRONG_ANSWER, "MARKER_ACTUAL", "MARKER_ERROR", 12, 345,
                 result.id))

    login(TEACHER)
    page = client.get(review_url(submission.id)).get_data(as_text=True)

    assert 'class="code-lines"' in page
    assert "<li><code>print(0)</code></li>" in page
    assert "Test 1" in page
    assert "Hidden" in page
    assert sandbox.WRONG_ANSWER in page
    for label in ("Input", "Expected output", "Actual output", "Console / error output"):
        assert label in page
    for value in ("MARKER_INPUT", "MARKER_EXPECTED", "MARKER_ACTUAL", "MARKER_ERROR"):
        assert value in page
    assert "Time: 12 ms" in page
    assert "Memory: 345 KB" in page

    css = client.get("/static/css/results.css").get_data(as_text=True)
    assert "counter-increment: code-line" in css
    assert "content: counter(code-line)" in css


def test_review_links_earlier_submissions_for_same_question(app, client, login, user_id):
    teacher = user_id(TEACHER)
    world = seed_exam(app, teacher, create_students(app, 1), question_count=2)
    first = world["submissions"][(0, 0)]
    other_question = world["submissions"][(0, 1)]
    with app.app_context():
        second = Submission.create(first.session_id, first.question_id, "print(99)", NOW)

    login(TEACHER)
    page = client.get(review_url(second.id)).get_data(as_text=True)

    assert "Submissions for this question" in page
    assert f'href="{review_url(first.id)}"' in page
    assert f'href="{review_url(second.id)}"' not in page
    assert f"Submission #{first.id}" in page
    assert "Current submission" in page
    assert f'href="{review_url(other_question.id)}"' not in page

    earlier = client.get(review_url(first.id))
    assert earlier.status_code == 200
    earlier_page = earlier.get_data(as_text=True)
    assert "<li><code>print(0)</code></li>" in earlier_page
    assert f'href="{review_url(second.id)}"' in earlier_page
    assert "Current submission" in earlier_page


def test_review_escapes_code_and_outputs_and_handles_deleted_test(app, client, login, user_id):
    teacher = user_id(TEACHER)
    world = seed_exam(app, teacher, create_students(app, 1), with_test_result=True)
    submission = world["submissions"][(0, 0)]
    code = '<script>alert("x")</script>\nprint(2)'
    with app.app_context():
        submission.save(code=code)
        result = SubmissionResult.for_submission(submission.id)[0]
        test_case = CaseRow.find_by_id(result.test_case_id)
        with get_db().transaction():
            get_db().execute(
                """UPDATE submission_results
                   SET stdout = %s, stderr = %s, status = %s
                   WHERE id = %s""",
                ("<img src=x onerror=alert(1)>", "<b>boom</b>",
                 sandbox.RUNTIME_ERROR, result.id))
        CaseRow.delete(test_case.id)

    login(TEACHER)
    response = client.get(review_url(submission.id))
    assert response.status_code == 200
    page = response.get_data(as_text=True)

    assert "&lt;script&gt;alert(" in page
    assert '<script>alert("x")</script>' not in page
    assert "&lt;img src=x onerror=alert(1)&gt;" in page
    assert "<img src=x onerror=alert(1)>" not in page
    assert "&lt;b&gt;boom&lt;/b&gt;" in page
    assert "<b>boom</b>" not in page
    assert "The test case for this result is no longer available." in page
    assert "Unavailable" in page
    assert "<li><code>print(2)</code></li>" in page
    assert sandbox.RUNTIME_ERROR in page


def test_grading_leads_from_the_exam_to_each_answers_review(app, client, login, user_id):
    teacher = user_id(TEACHER)
    world = seed_exam(app, teacher, create_students(app, 1))
    submission = world["submissions"][(0, 0)]

    login(TEACHER)
    page = client.get("/teacher/grading").get_data(as_text=True)
    attempt_url = f"/teacher/grading/sessions/{submission.session_id}"
    assert f'href="{attempt_url}"' in page

    # the whole attempt is checked in one place: each answer's override form is right there
    attempt = client.get(attempt_url).get_data(as_text=True)
    assert f'action="/teacher/submissions/{submission.id}/override"' in attempt
    assert f'href="{review_url(submission.id)}"' not in attempt

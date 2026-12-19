"""Submission review details for teachers: numbered code, test data and history (US-23)."""
from app.database import get_db
from app.models.submission_result import SubmissionResult
from app.models.test_case import TestCase as CaseRow
from app.services import sandbox
from tests.conftest import TEACHER
from tests.test_results import create_students, review_url, seed_exam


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

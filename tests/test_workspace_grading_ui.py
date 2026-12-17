"""US-22 (6/8): the workspace submits to the grading queue and polls for the result."""
from tests.conftest import STUDENT

SCRIPT = "/static/js/exam_workspace.js"


def workspace_js(client):
    response = client.get(SCRIPT)
    assert response.status_code == 200
    return response.get_data(as_text=True)


def test_workspace_script_submits_to_the_grading_queue(client):
    js = workspace_js(client)
    assert 'fetch("/api/submissions"' in js
    assert "session_id: SESSION_ID" in js
    assert "question_id: question.id" in js


def test_workspace_script_polls_the_submission_every_three_seconds(client):
    js = workspace_js(client)
    assert "const POLL_MS = 3000;" in js
    assert 'getJson("/api/submissions/" + submissionId)' in js
    assert "setTimeout(poll, POLL_MS)" in js
    assert "setInterval(poll" not in js          # a setTimeout chain, not setInterval


def test_workspace_script_stops_polling_when_graded_or_errored(client):
    js = workspace_js(client)
    assert 'body.status === "graded" || body.status === "error"' in js
    assert "stopAllPolling" in js                # cleared on lock and beforeunload
    assert 'addEventListener("beforeunload", stopAllPolling)' in js


def test_workspace_script_no_longer_posts_to_the_old_answers_route(client):
    js = workspace_js(client)
    assert "/answers" not in js


def test_workspace_page_still_renders_for_a_logged_in_student(client, login):
    login(STUDENT)
    response = client.get("/student/exam-workspace")
    assert response.status_code == 200
    assert b"workspaceRoot" in response.data

"""US-22: the workspace submits to the grading queue, polls it, and shows the scored result."""
from tests.conftest import STUDENT

SCRIPT = "/static/js/exam_workspace.js"


def workspace_js(client):
    response = client.get(SCRIPT)
    assert response.status_code == 200
    return response.get_data(as_text=True)


def test_workspace_script_submits_to_the_grading_queue(client):
    js = workspace_js(client)
    # US-18: an exam has no per-question submit; Submit exam queues every answer at once
    assert 'fetch("/api/sessions/" + SESSION_ID + "/submit"' in js
    assert "question_id: question.id, code: stateFor(question.number).code" in js
    assert "JSON.stringify({ answers: answers })" in js
    assert "onSubmitSolution" not in js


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


# ---------- US-22 (7/8): score and coloured badges ----------

def test_workspace_script_knows_every_grading_status(client):
    js = workspace_js(client)
    for status in ("Accepted", "Wrong Answer", "Time Limit", "Memory Limit",
                   "Compile Error", "Runtime Error", "Internal Error"):
        assert f'"{status}"' in js
    for label in ("Wrong answer", "Too slow", "Memory limit", "Compile error",
                  "Runtime error", "Grader problem"):
        assert label in js


def test_workspace_script_shows_score_out_of_max_points_and_hides_tests(client):
    js = workspace_js(client)
    assert "max_points" in js
    assert "tests_passed" in js
    assert "tests_total" in js
    assert "Hidden test" in js
    assert '"Score "' in js
    assert "This submission could not be scored. It was not marked wrong." in js


def test_workspace_css_has_result_badges_with_a_tone_per_outcome(client):
    css = client.get("/static/css/exam_workspace.css").get_data(as_text=True)
    assert ".result-badge" in css
    for tone in ("tone-pass", "tone-fail", "tone-warn", "tone-runtime", "tone-fault"):
        assert tone in css


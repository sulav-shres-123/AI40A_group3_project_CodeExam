"""US-20 frontend: the workspace follows a queued submission until it is graded."""
from pathlib import Path

WORKSPACE_JS = Path(__file__).resolve().parent.parent / "app/static/js/exam_workspace.js"
WORKSPACE_HTML = (Path(__file__).resolve().parent.parent
                  / "app/templates/student/exam_workspace.html")


def test_workspace_polls_the_submissions_api():
    source = WORKSPACE_JS.read_text(encoding="utf-8")
    assert "/api/submissions/" in source
    assert "function startPolling" in source
    assert "function resumePolling" in source


def test_workspace_shows_every_grading_state():
    source = WORKSPACE_JS.read_text(encoding="utf-8")
    for label in ("Queued", "Grading", "Graded", "Error"):
        assert label in source


def test_workspace_has_the_status_and_score_facts():
    page = WORKSPACE_HTML.read_text(encoding="utf-8")
    assert 'id="lastStatus"' in page
    # an exam is graded after Submit exam, so its rail shows the answer's state, not a score
    assert 'id="lastScore"' not in page

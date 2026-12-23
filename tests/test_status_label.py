"""Submission lists stop saying "in progress" when grading has been queued for long."""
from datetime import datetime, timedelta

from app.services.results import SLOW_QUEUE_MINUTES, status_label

NOW = datetime(2026, 12, 23, 10, 0)


def test_fresh_queue_and_running_say_in_progress():
    assert status_label("queued", NOW - timedelta(minutes=2), NOW) == "Grading in progress"
    assert status_label("running", NOW - timedelta(hours=2), NOW) == "Grading in progress"


def test_long_queue_says_grading_is_delayed_but_saved():
    old = NOW - timedelta(minutes=SLOW_QUEUE_MINUTES + 1)
    label = status_label("queued", old, NOW)
    assert "saved" in label and "delayed" in label


def test_finished_states_keep_their_labels():
    assert status_label("graded", NOW, NOW) == "Graded"
    assert status_label("error", NOW, NOW) == "Grading failed"
    assert status_label("queued", None, NOW) == "Grading in progress"

"""The worker's log must show what happened to a submission, and never the student's code."""
import logging

import pytest

from tests.test_worker_recovery import accepts_all, outage, seed
from worker import run as worker_run
from worker.run import main, tick


@pytest.fixture
def log(caplog):
    caplog.set_level(logging.INFO, logger="codeexam.worker")
    return lambda: [(record.levelname, record.getMessage()) for record in caplog.records
                    if record.name == "codeexam.worker"]


def test_a_graded_submission_is_logged_from_claim_to_finish(app, user_id, monkeypatch, log):
    submission_id = seed(app, user_id)[0]
    monkeypatch.setattr(worker_run, "sandbox_is_up", lambda: True)
    monkeypatch.setattr("worker.grading.run_tests", accepts_all)

    with app.app_context():
        assert tick() is True

    assert log() == [("INFO", f"claimed submission #{submission_id}"),
                     ("INFO", f"finished submission #{submission_id}: graded")]


def test_judge0_being_down_is_logged_as_a_warning(app, user_id, monkeypatch, log):
    submission_id = seed(app, user_id)[0]
    monkeypatch.setattr(worker_run, "sandbox_is_up", lambda: False)
    with app.app_context():
        tick()
    assert log() == [("WARNING", "Judge0 is not answering; submissions stay queued")]

    monkeypatch.setattr(worker_run, "sandbox_is_up", lambda: True)
    monkeypatch.setattr("worker.grading.run_tests", outage)
    with app.app_context():
        tick()
    assert ("WARNING", f"submission #{submission_id} was put back in the queue") in log()


def test_an_unexpected_error_is_logged_with_its_traceback(app, user_id, monkeypatch, caplog, log):
    submission_id = seed(app, user_id)[0]

    def broken(_):
        raise RuntimeError("something new")
    monkeypatch.setattr(worker_run, "sandbox_is_up", lambda: True)
    monkeypatch.setattr(worker_run, "grade", broken)

    with app.app_context():
        assert tick() is True               # one bad row never stops the worker

    assert ("ERROR", f"submission #{submission_id} failed") in log()
    assert "RuntimeError: something new" in caplog.text      # the cause can be found later
    assert "print(1)" not in caplog.text                     # the student's code is not logged


def test_once_drains_the_queue_and_stops(app, user_id, monkeypatch, log):
    ids = seed(app, user_id, count=2)
    monkeypatch.setattr(worker_run, "create_app", lambda: app)
    monkeypatch.setattr(worker_run, "sandbox_is_up", lambda: True)
    monkeypatch.setattr("worker.grading.run_tests", accepts_all)

    assert main(["--once"]) == 0

    messages = [message for _, message in log()]
    assert messages[0] == "worker started"
    assert [m for m in messages if m.startswith("finished")] == [
        f"finished submission #{i}: graded" for i in ids]

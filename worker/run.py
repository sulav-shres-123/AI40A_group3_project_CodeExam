"""Run the grading worker:  venv\\Scripts\\python.exe -m worker.run

Every tick runs inside a fresh app context, so its database connection is closed at the end
of the tick instead of piling up while the worker runs for days. --once drains whatever is
queued and exits, which is handy for tests and for one-off checks.

The log shows the time, the level and the submission id, never a student's name or code.
"""
import argparse
import logging
import time

from flask import current_app

from app import create_app
from app.services.judge0_client import Judge0Client
from worker.grading import grade
from worker.queue import claim_one, has_work, reclaim_stale
from worker.sweep import finalise_expired

log = logging.getLogger("codeexam.worker")


def sandbox_is_up():
    return Judge0Client.from_config(current_app.config).is_alive()


def tick():
    """One pass: close expired sessions, rescue abandoned claims, then claim and grade the
    oldest queued row. True if a row was finished, so the next one can start at once.
    False means wait before trying again: the queue is empty or Judge0 is not coping.

    Nothing is claimed while Judge0 is down. Each claim uses up one of a submission's few
    attempts, so claiming during an outage would turn a whole class's work into errors.
    """
    finalise_expired()
    reclaim_stale()
    if not has_work():
        return False
    if not sandbox_is_up():
        log.warning("Judge0 is not answering; submissions stay queued")
        return False
    submission_id = claim_one()
    if submission_id is None:
        return False
    log.info("claimed submission #%s", submission_id)
    try:
        row = grade(submission_id)
        if row is not None and row.status == "queued":   # put back after a grader fault
            log.warning("submission #%s was put back in the queue", submission_id)
            return False
        if row is not None:
            log.info("finished submission #%s: %s", submission_id, row.status)
    except Exception:   # one bad row must never stop the worker
        log.exception("submission #%s failed", submission_id)
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(prog="worker.run", description="Grade queued submissions.")
    parser.add_argument("--once", action="store_true", help="drain the queue, then exit")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app = create_app()
    log.info("worker started")
    while True:
        with app.app_context():
            worked = tick()
        if not worked:
            if args.once:
                return 0
            time.sleep(app.config["WORKER_POLL_SECONDS"])


if __name__ == "__main__":
    raise SystemExit(main())

"""Run the grading worker:  venv\\Scripts\\python.exe -m worker.run

Every tick runs inside a fresh app context, so its database connection is closed at the end
of the tick instead of piling up while the worker runs for days. --once drains whatever is
queued and exits, which is handy for tests and for one-off checks.
"""
import argparse
import time

from flask import current_app

from app import create_app
from app.services.judge0_client import Judge0Client
from worker.grading import grade
from worker.queue import claim_one, has_work, reclaim_stale
from worker.sweep import finalise_expired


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
        print("Judge0 is not answering; submissions stay queued", flush=True)
        return False
    submission_id = claim_one()
    if submission_id is None:
        return False
    print(f"claimed #{submission_id}", flush=True)
    try:
        row = grade(submission_id)
        if row is not None and row.status == "queued":   # put back after a grader fault
            return False
    except Exception as exc:   # one bad row must never stop the worker
        print(f"submission #{submission_id} failed: {exc}", flush=True)
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(prog="worker.run", description="Grade queued submissions.")
    parser.add_argument("--once", action="store_true", help="drain the queue, then exit")
    args = parser.parse_args(argv)

    app = create_app()
    while True:
        with app.app_context():
            worked = tick()
        if not worked:
            if args.once:
                return 0
            time.sleep(app.config["WORKER_POLL_SECONDS"])


if __name__ == "__main__":
    raise SystemExit(main())

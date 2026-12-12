"""Run the grading worker:  venv\\Scripts\\python.exe -m worker.run

Every tick runs inside a fresh app context, so its database connection is closed at the end
of the tick instead of piling up while the worker runs for days. --once drains whatever is
queued and exits, which is handy for tests and for one-off checks.
"""
import argparse
import time

from app import create_app
from worker.grading import grade
from worker.queue import claim_one, reclaim_stale
from worker.sweep import finalise_expired


def tick():
    """One pass: close expired sessions, rescue abandoned claims, then claim and grade the
    oldest queued row. True if a row was claimed."""
    finalise_expired()
    reclaim_stale()
    submission_id = claim_one()
    if submission_id is None:
        return False
    print(f"claimed #{submission_id}", flush=True)
    try:
        grade(submission_id)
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

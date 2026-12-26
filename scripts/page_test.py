"""Measure the main pages, with the database connection pool off and on.

    python -m scripts.page_test --json docs/results/page-test.json

Uses the throwaway test database (never the real one) with a class of 30 graded students, and the
production server (serve.py). One visitor asks for each page many times, one request after another,
so the numbers show the work behind a page and not the queue. Judge0 isn't needed.
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from scripts import load_test as load                  # sets the test database and port first

import requests                                        # noqa: E402

from app import create_app                             # noqa: E402
from app.database import get_db                        # noqa: E402
from app.services import clock                         # noqa: E402


def grade_everyone(app, question_id, people):
    """Give each student a graded answer, so the teacher's pages have something to show."""
    with app.app_context():
        db = get_db()
        now = clock.now()
        with db.transaction():
            tests = db.fetch_all("SELECT id, position, is_hidden FROM test_cases"
                                 " WHERE question_id = %s", (question_id,))
            for person in people:
                submission = db.execute(
                    "INSERT INTO submissions (session_id, question_id, code, submitted_at, status,"
                    " auto_score, tests_passed, tests_total, graded_at)"
                    " VALUES (%s, %s, %s, %s, 'graded', 10, %s, %s, %s)",
                    (person["session_id"], question_id, load.CODE, now, len(tests), len(tests), now))
                for test in tests:
                    db.execute("INSERT INTO submission_results (submission_id, test_case_id,"
                               " position, is_hidden, status) VALUES (%s, %s, %s, %s, 'Accepted')",
                               (submission, test["id"], test["position"], test["is_hidden"]))


def memory_mb(port):
    """Memory of the process listening on `port`, or None if it can't be read (Windows only)."""
    if sys.platform != "win32":
        return None
    command = (f"(Get-Process -Id (Get-NetTCPConnection -LocalPort {port} -State Listen)"
               "[0].OwningProcess).WorkingSet64")
    done = subprocess.run(["powershell", "-NoProfile", "-Command", command],
                          capture_output=True, text=True)
    return round(int(done.stdout) / 1024 / 1024) if done.stdout.strip().isdigit() else None


def measure(pages, visitors, pool_size, runs):
    load.os.environ["DB_POOL_SIZE"] = str(pool_size)    # read by the server we start
    server = load.start("serve.py")
    try:
        for _ in range(100):
            try:
                requests.get(load.BASE + "/login", timeout=2)
                break
            except requests.RequestException:
                time.sleep(0.2)
        signed_in = {email: load.Visitor(email) for email in visitors}
        before = memory_mb(load.PORT)
        times = {}
        for name, email, path in pages:
            visitor = signed_in[email]
            if visitor.request("GET", path).status_code != 200:    # warm up, and check it works
                raise SystemExit(f"{path} did not answer 200")
            taken = []
            for _ in range(runs):
                started = time.perf_counter()
                visitor.request("GET", path)
                taken.append((time.perf_counter() - started) * 1000)
            result = load.summary(taken)
            times[name] = {"median_ms": round(result["median"], 1), "p95_ms": round(result["p95"], 1)}
        return {"pool_size": pool_size, "pages": times,
                "server_memory_mb": {"before": before, "after": memory_mb(load.PORT)}}
    finally:
        load.stop(server)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=int, default=100)
    parser.add_argument("--json", help="also save the results to this file")
    args = parser.parse_args(argv)

    app = create_app()
    if app.config["MYSQL_DATABASE"] != load.DATABASE:
        raise SystemExit("Refusing to run: this test empties its database.")
    question_id, people = load.prepare(app, 30, 5)
    grade_everyone(app, question_id, people)
    with app.app_context():
        exam_id = get_db().fetch_one("SELECT id FROM exams")["id"]
    student, teacher = people[0]["email"], "teacher@load.test"
    pages = [
        ("Student: my exams", student, "/student/exams"),
        ("Student: dashboard", student, "/student/dashboard"),
        ("Teacher: dashboard", teacher, "/teacher/dashboard"),
        ("Teacher: results of 30 students", teacher, f"/teacher/exams/{exam_id}/results"),
        ("Teacher: live monitor (polled)", teacher, f"/api/exams/{exam_id}/monitor"),
        ("Teacher: question bank", teacher, "/teacher/question-bank"),
    ]
    # Off, on, off, on: so a slow moment on this computer can't favour one side.
    results = [measure(pages, (student, teacher), size, args.runs) for size in (0, 8, 0, 8)]
    print(json.dumps(results, indent=2))
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

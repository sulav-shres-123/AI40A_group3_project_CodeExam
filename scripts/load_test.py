"""Load test (NFR-02): a whole class submits at the same moment.

    python -m scripts.load_test                       # 30 students, then 1 and 2 workers
    python -m scripts.load_test --students 30 --workers 1 2 --json docs/results/load-test.json

It uses the throwaway test database (never the real one), the production server (serve.py),
real grading workers and the real Judge0 sandbox, so Judge0 must be running. It checks more
than speed: every submission must be graded exactly once, with the right score.

Repeat each round (--workers 1 2 1 2 1 2) before comparing times, and keep the computer awake:
if it sleeps during a round, that round's times are meaningless.
"""
import argparse
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from datetime import timedelta
from pathlib import Path

DATABASE = "codeexam_test"
PORT = 8010
ROOT = Path(__file__).resolve().parent.parent
PASSWORD = "load-test-pass-1"
CODE = "a, b = map(int, input().split())\nprint(a + b)\n"
# Must be set before config.py is imported, here and in the processes we start.
os.environ.update(MYSQL_DATABASE=DATABASE, APP_ENV="production", MAIL_BACKEND="off",
                  WEB_PORT=str(PORT), OPENROUTER_API_KEY="", PYTHONUNBUFFERED="1")

import requests                                        # noqa: E402

from app import create_app                             # noqa: E402
from app.database import get_db                        # noqa: E402
from app.models.exam import Exam                       # noqa: E402
from app.models.exam_session import ExamSession        # noqa: E402
from app.models.question import Question               # noqa: E402
from app.models.school_class import SchoolClass        # noqa: E402
from app.models.user import User                       # noqa: E402
from app.services import clock                         # noqa: E402

BASE = f"http://127.0.0.1:{PORT}"


def prepare(app, students, tests):
    """One class, one open exam with one question, and a started session per student."""
    from tests.conftest import _reset_test_database
    _reset_test_database()
    with app.app_context():
        teacher = User.create("Load Teacher", "teacher@load.test", PASSWORD, "teacher")
        school_class = SchoolClass.create("Load", "A", teacher.id)
        now = clock.now()
        exam = Exam.create(teacher.id, "Load test", 60, opens_at=now - timedelta(minutes=5),
                           closes_at=now + timedelta(hours=3), status="published")
        question = Question.create(exam.id, teacher.id, "Add two numbers", "Print a + b.",
                                   points=10)
        people = []
        with get_db().transaction() as db:
            db.execute("INSERT INTO exam_classes (exam_id, class_id) VALUES (%s, %s)",
                       (exam.id, school_class.id))
            for number in range(tests):
                db.execute(
                    "INSERT INTO test_cases (question_id, stdin, expected_stdout, is_hidden,"
                    " weight, position) VALUES (%s, %s, %s, %s, 1, %s)",
                    (question.id, f"{number} {number}", str(number * 2), int(number > 0),
                     number + 1))
            for number in range(students):
                student = User.create(f"Student {number:02d}", f"s{number:02d}@load.test",
                                      PASSWORD, "student")
                school_class.add_student(student.id)
                session = ExamSession.create(exam.id, student.id, now, now + timedelta(hours=1))
                people.append({"email": student.email, "session_id": session.id})
        return question.id, people


class Visitor:
    """A signed-in student. The login cookie is HTTPS-only, so it is passed on by hand."""

    def __init__(self, email):
        self.cookie = None
        page = self.request("GET", "/login")
        self.token = re.search(r'name="csrf-token" content="([^"]+)"', page.text)[1]
        reply = self.request("POST", "/login", data={"csrf_token": self.token, "email": email,
                                                      "password": PASSWORD})
        if reply.status_code != 302:
            raise SystemExit(f"Login failed for {email}: {reply.status_code}")
        page = self.request("GET", "/student/exams")
        self.token = re.search(r'name="csrf-token" content="([^"]+)"', page.text)[1]

    def request(self, method, path, **kwargs):
        headers = kwargs.pop("headers", {})
        if self.cookie:
            headers["Cookie"] = f"session={self.cookie}"
        reply = requests.request(method, BASE + path, headers=headers, timeout=60,
                                 allow_redirects=False, **kwargs)
        self.cookie = reply.cookies.get("session") or self.cookie
        return reply


def submit_together(visitors, people, question_id):
    """Every student presses Submit at the same instant. Returns seconds per response."""
    barrier, seconds, codes = threading.Barrier(len(visitors)), [], []

    def one(visitor, person):
        barrier.wait()
        started = time.perf_counter()
        reply = visitor.request(
            "POST", f"/api/sessions/{person['session_id']}/submit",
            headers={"X-CSRFToken": visitor.token},
            json={"answers": [{"question_id": question_id, "code": CODE}]})
        seconds.append(time.perf_counter() - started)
        codes.append(reply.status_code)

    threads = [threading.Thread(target=one, args=pair) for pair in zip(visitors, people)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return seconds, codes


def start(*command):
    """Run python with these arguments. Its output goes to a file, not a pipe: a full pipe
    that nobody reads would make the program wait forever."""
    log = tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace")
    process = subprocess.Popen([sys.executable, *command], cwd=ROOT,
                               stdout=log, stderr=subprocess.STDOUT)
    process.log = log
    return process


def stop(process):
    process.terminate()
    process.wait(timeout=20)
    process.log.seek(0)
    output = process.log.read()
    process.log.close()
    return output


def wait_until_graded(app, expected, limit):
    """Watch the queue until every row is graded. Returns seconds after the start, per row."""
    started, done = time.perf_counter(), {}
    while time.perf_counter() - started < limit:
        with app.app_context():
            rows = get_db().fetch_all("SELECT id FROM submissions WHERE status = 'graded'")
        for row in rows:
            done.setdefault(row["id"], time.perf_counter() - started)
        if len(done) == expected:
            break
        time.sleep(0.2)
    return sorted(done.values())


def summary(values):
    ordered = sorted(values)
    at = lambda share: ordered[min(len(ordered) - 1, int(share * len(ordered)))]
    return {"median": round(statistics.median(ordered), 3), "p95": round(at(0.95), 3),
            "max": round(ordered[-1], 3)}


def run_round(app, students, tests, workers, limit):
    question_id, people = prepare(app, students, tests)
    server = start("serve.py")
    try:
        for _ in range(100):
            try:
                requests.get(BASE + "/login", timeout=2)
                break
            except requests.RequestException:
                time.sleep(0.2)
        visitors = [Visitor(person["email"]) for person in people]
        seconds, codes = submit_together(visitors, people, question_id)
    finally:
        stop(server)

    with app.app_context():
        queued = get_db().fetch_one("SELECT COUNT(*) AS n FROM submissions"
                                    " WHERE status = 'queued'")["n"]
    crew = [start("-m", "worker.run") for _ in range(workers)]
    try:
        finished = wait_until_graded(app, students, limit)
    finally:
        logs = [stop(worker) for worker in crew]

    claimed = [re.findall(r"claimed #(\d+)", log) for log in logs]
    everything = [number for part in claimed for number in part]
    with app.app_context():
        right = get_db().fetch_one(
            "SELECT COUNT(*) AS n FROM submissions WHERE status = 'graded' AND auto_score = 10"
            " AND tests_passed = %s AND attempts = 1", (tests,))["n"]
        result_rows = get_db().fetch_one("SELECT COUNT(*) AS n FROM submission_results")["n"]
    return {
        "workers": workers, "students": students, "tests_per_submission": tests,
        "accepted_responses": sum(code == 200 for code in codes),
        "submit_seconds": summary(seconds),
        "queued_before_grading": queued,
        "graded": len(finished),
        "graded_with_full_marks_first_time": right,
        "claimed_per_worker": [len(part) for part in claimed],
        "claimed_twice": len(everything) - len(set(everything)),
        "result_rows": result_rows,
        "seconds_until_graded": summary(finished) if finished else None,
        "submissions_per_minute": round(60 * len(finished) / finished[-1], 1) if finished else 0,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--students", type=int, default=30)
    parser.add_argument("--tests", type=int, default=5, help="test cases per submission")
    parser.add_argument("--workers", type=int, nargs="+", default=[1, 2])
    parser.add_argument("--limit", type=int, default=600, help="seconds to wait for grading")
    parser.add_argument("--json", help="also save the results to this file")
    args = parser.parse_args(argv)

    app = create_app()
    if app.config["MYSQL_DATABASE"] != DATABASE:
        raise SystemExit("Refusing to run: this test empties its database.")
    rounds = []
    for workers in args.workers:
        rounds.append(run_round(app, args.students, args.tests, workers, args.limit))
        print(json.dumps(rounds[-1], indent=2), flush=True)
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(rounds, indent=2) + "\n", encoding="utf-8")
    return 0 if all(r["graded_with_full_marks_first_time"] == args.students
                    and r["claimed_twice"] == 0 for r in rounds) else 1


if __name__ == "__main__":
    raise SystemExit(main())

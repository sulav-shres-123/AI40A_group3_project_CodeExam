"""Measure the index behind the worker's deadline check, with it and without it.

    python -m scripts.index_test --json docs/results/index-test.json

The worker asks "which active sessions are past their deadline?" every 2 seconds, all day, so
this query matters more than any page. The script fills the throwaway test database (never the
real one) with a year of exams: 100 exams, 200 students each, 20 sessions still running.
"""
import argparse
import json
import os
import statistics
import time
from datetime import timedelta
from pathlib import Path

DATABASE = "codeexam_test"
os.environ.update(MYSQL_DATABASE=DATABASE, MAIL_BACKEND="off")   # before config.py is imported

from app import create_app                             # noqa: E402
from app.database import get_db                        # noqa: E402
from app.models.exam import Exam                       # noqa: E402
from app.models.user import User                       # noqa: E402
from app.services import clock                         # noqa: E402

EXAMS, STUDENTS, STILL_ACTIVE = 100, 200, 20
QUERY = ("SELECT id, exam_id FROM exam_sessions WHERE status = 'active' AND deadline_at <= %s"
         " ORDER BY id LIMIT 50 FOR UPDATE SKIP LOCKED")


def fill(db):
    teacher = User.create("Teacher", "teacher@index.test", "index-test-1", "teacher").id
    now = clock.now()
    with db.transaction():
        for number in range(STUDENTS):
            db.execute("INSERT INTO users (name, email, password_hash, role)"
                       " VALUES (%s, %s, 'x', 'student')", (f"S{number}", f"s{number}@index.test"))
        students = [row["id"] for row in
                    db.fetch_all("SELECT id FROM users WHERE role = 'student' ORDER BY id")]
        for number in range(EXAMS):
            exam = Exam.create(teacher, f"Exam {number}", 60, status="published")
            for place, student in enumerate(students):
                active = number == EXAMS - 1 and place < STILL_ACTIVE
                start = now if active else now - timedelta(days=EXAMS - number)
                db.execute(
                    "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at,"
                    " status) VALUES (%s, %s, %s, %s, %s)",
                    (exam.id, student, start, start + timedelta(hours=1),
                     "active" if active else "submitted"))
    db.fetch_all("ANALYZE TABLE exam_sessions")


def measure(db, visible, runs):
    db.execute("ALTER TABLE exam_sessions ALTER INDEX idx_es_sweep "
               + ("VISIBLE" if visible else "INVISIBLE"))
    plan = db.fetch_one("EXPLAIN " + QUERY, (clock.now(),))
    times = []
    for _ in range(runs):
        with db.transaction():
            started = time.perf_counter()
            db.fetch_all(QUERY, (clock.now(),))
            times.append((time.perf_counter() - started) * 1000)
    return {"index": visible, "key_used": plan["key"], "access": plan["type"],
            "rows_examined_estimate": plan["rows"], "extra": plan["Extra"],
            "median_ms": round(statistics.median(times), 3)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=int, default=200)
    parser.add_argument("--json", help="also save the results to this file")
    args = parser.parse_args(argv)
    from tests.conftest import _reset_test_database

    app = create_app()
    if app.config["MYSQL_DATABASE"] != DATABASE:
        raise SystemExit("Refusing to run: this test empties its database.")
    _reset_test_database()
    with app.app_context():
        db = get_db()
        fill(db)
        rows = db.fetch_one("SELECT COUNT(*) AS n FROM exam_sessions")["n"]
        results = {"sessions": rows, "runs": args.runs,
                   "without": measure(db, False, args.runs), "with": measure(db, True, args.runs)}
    print(json.dumps(results, indent=2))
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

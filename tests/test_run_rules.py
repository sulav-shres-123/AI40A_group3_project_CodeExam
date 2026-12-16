"""US-15: the exam's Run and Run tests buttons follow the exam rules.

- Run inside an exam session stops at the server deadline (409 "Time is up.") and when the
  session has ended; another student's session is 403.
- Run tests runs the question's sample tests on the server, all in one request. Hidden
  tests are never run and never returned.
- Each student may run RUN_LIMIT_PER_MINUTE times a minute; more gets 429 + Retry-After.
- The console shows the real error: Judge0's "script.py" is shown as "solution.py".

Judge0 is faked, so these tests run on every laptop.
"""
from datetime import datetime, timedelta

import pytest

from app.controllers.api import run_api
from app.database import get_db
from app.models.exam import Exam
from app.models.question import Question
from app.models.test_case import TestCase as SampleTest
from app.services.rate_limit import RateLimiter
from app.services.sandbox import TestRunResult
from tests.conftest import STUDENT, TEACHER

OPENS = datetime(2026, 12, 10, 9, 0)
STARTED = OPENS + timedelta(minutes=10)
DEADLINE = STARTED + timedelta(minutes=60)
DURING = STARTED + timedelta(minutes=5)

TRACEBACK = ('Traceback (most recent call last):\n'
             '  File "script.py", line 1, in <module>\n'
             '    a = input()\n'
             'EOFError: EOF when reading a line\n')


def set_now(monkeypatch, moment):
    monkeypatch.setattr("app.services.clock.now", lambda: moment)


def add_session(app, exam_id, student_id, status="active"):
    with app.app_context():
        db = get_db()
        with db.transaction():
            return db.execute(
                "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at, status)"
                " VALUES (%s, %s, %s, %s, %s)", (exam_id, student_id, STARTED, DEADLINE, status))


@pytest.fixture
def world(app, user_id):
    """A published exam: one question with two sample tests and one hidden test, and an
    active session for STUDENT. A second exam's question is used for the 404 check."""
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    with app.app_context():
        exam = Exam.create(teacher, "Midterm", 60, opens_at=OPENS,
                           closes_at=OPENS + timedelta(hours=3), status="published")
        question = Question.create(exam.id, teacher, "Add", "Print a + b.", position=1, points=10)
        first = SampleTest.create(question.id, "1 2\n", "3\n")
        second = SampleTest.create(question.id, "4 5\n", "9\n")
        hidden = SampleTest.create(question.id, "SECRET-IN", "SECRET-OUT", is_hidden=True)
        other_exam = Exam.create(teacher, "Other", 60, opens_at=OPENS, status="published")
        other_question = Question.create(other_exam.id, teacher, "Other", "S", position=1,
                                         points=5)
    return {"exam": exam.id, "question": question.id, "other_question": other_question.id,
            "samples": [_id(first), _id(second)], "hidden": _id(hidden),
            "session": add_session(app, exam.id, student)}


def _id(record):
    return getattr(record, "id", record)


def fake_sandbox(calls, status="Accepted", stdout="3\n", stderr=""):
    def fake_run(code, tests, **kwargs):
        calls.append(tests)
        return [TestRunResult(test.id, status, stdout, stderr, 12, 9000, "tok") for test in tests]
    return fake_run


@pytest.fixture
def sandbox(monkeypatch):
    calls = []
    monkeypatch.setattr(run_api, "run_tests", fake_sandbox(calls))
    return calls


def run(client, **body):
    return client.post("/api/student/run", json={"code": "print(3)", **body})


# ---------------------------------------------------------------- the deadline
def test_run_in_the_session_works_before_the_deadline(client, login, world, sandbox,
                                                     monkeypatch):
    set_now(monkeypatch, DURING)
    login(STUDENT)
    response = run(client, session_id=world["session"], stdin="1 2\n")
    assert response.status_code == 200
    assert response.get_json()["stdout"] == "3\n"
    assert response.get_json()["stdin"] == "1 2\n"
    assert len(sandbox) == 1


@pytest.mark.parametrize("moment", [DEADLINE, DEADLINE + timedelta(seconds=1)])
def test_run_after_the_deadline_is_409_and_nothing_runs(client, login, world, sandbox,
                                                       monkeypatch, moment):
    set_now(monkeypatch, moment)
    login(STUDENT)
    response = run(client, session_id=world["session"])
    assert response.status_code == 409
    assert response.get_json()["message"] == "Time is up."
    assert sandbox == []


def test_run_tests_after_the_deadline_is_409(client, login, world, sandbox, monkeypatch):
    set_now(monkeypatch, DEADLINE)
    login(STUDENT)
    response = run(client, session_id=world["session"], samples=True,
                   question_id=world["question"])
    assert response.status_code == 409
    assert sandbox == []


def test_run_after_the_exam_was_submitted_is_409(client, app, login, world, sandbox,
                                                 monkeypatch):
    set_now(monkeypatch, DURING)
    with app.app_context():
        db = get_db()
        with db.transaction():
            db.execute("UPDATE exam_sessions SET status = 'submitted' WHERE id = %s",
                       (world["session"],))
    login(STUDENT)
    response = run(client, session_id=world["session"])
    assert response.status_code == 409
    assert response.get_json()["message"] == "This exam session has ended."
    assert sandbox == []


def test_run_in_another_students_session_is_403(client, app, login, world, sandbox,
                                                monkeypatch, make_user):
    set_now(monkeypatch, DURING)
    other = make_user("student")
    with app.app_context():
        email = get_db().fetch_one("SELECT email FROM users WHERE id = %s", (other,))["email"]
    client.post("/login", data={"email": email, "password": "extra-pass-1"})
    assert run(client, session_id=world["session"]).status_code == 403
    assert sandbox == []


def test_unknown_session_is_404_and_bad_id_is_400(client, login, world, sandbox):
    login(STUDENT)
    assert run(client, session_id=999999).status_code == 404
    assert run(client, session_id="abc").status_code == 400
    assert run(client, session_id=True).status_code == 400
    assert sandbox == []


# ---------------------------------------------------------------- Run tests
def test_run_tests_runs_only_the_sample_tests_in_one_request(client, login, world, sandbox,
                                                           monkeypatch):
    set_now(monkeypatch, DURING)
    login(STUDENT)
    response = run(client, session_id=world["session"], samples=True,
                   question_id=world["question"])

    assert response.status_code == 200
    assert len(sandbox) == 1                                  # one sandbox batch
    assert [test.id for test in sandbox[0]] == world["samples"]
    assert world["hidden"] not in [test.id for test in sandbox[0]]
    body = response.get_json()
    assert body["total"] == 2 and body["passed"] == 2
    assert [row["number"] for row in body["results"]] == [1, 2]
    assert body["results"][0]["stdin"] == "1 2\n"
    assert body["results"][0]["expected_output"] == "3\n"
    assert "SECRET" not in response.get_data(as_text=True)


def test_run_tests_uses_the_servers_expected_output_not_the_clients(client, login, world,
                                                                   sandbox, monkeypatch):
    set_now(monkeypatch, DURING)
    login(STUDENT)
    run(client, session_id=world["session"], samples=True, question_id=world["question"],
        expected_output="anything", stdin="anything")
    assert [test.expected_output for test in sandbox[0]] == ["3\n", "9\n"]


def test_run_tests_counts_wrong_answers(client, login, world, monkeypatch):
    set_now(monkeypatch, DURING)
    calls = []
    monkeypatch.setattr(run_api, "run_tests", fake_sandbox(calls, "Wrong Answer", "0\n"))
    login(STUDENT)
    body = run(client, session_id=world["session"], samples=True,
               question_id=world["question"]).get_json()
    assert body["passed"] == 0 and body["total"] == 2
    assert {row["status"] for row in body["results"]} == {"Wrong Answer"}


def test_run_tests_needs_a_session_and_a_question_of_that_exam(client, login, world,
                                                              sandbox, monkeypatch):
    set_now(monkeypatch, DURING)
    login(STUDENT)
    assert run(client, samples=True, question_id=world["question"]).status_code == 400
    assert run(client, session_id=world["session"], samples=True).status_code == 400
    assert run(client, session_id=world["session"], samples=True,
               question_id=world["other_question"]).status_code == 404
    assert sandbox == []


def test_run_tests_without_sample_tests_is_400(client, app, login, world, sandbox,
                                               monkeypatch, user_id):
    set_now(monkeypatch, DURING)
    with app.app_context():
        bare = Question.create(world["exam"], user_id(TEACHER), "Bare", "S", position=2,
                               points=5)
        SampleTest.create(bare.id, "x", "y", is_hidden=True)      # hidden only
    login(STUDENT)
    response = run(client, session_id=world["session"], samples=True, question_id=bare.id)
    assert response.status_code == 400
    assert sandbox == []


# ---------------------------------------------------------------- real error output
def test_the_real_traceback_is_returned_with_the_students_file_name(client, login,
                                                                    monkeypatch):
    calls = []
    monkeypatch.setattr(run_api, "run_tests",
                        fake_sandbox(calls, "Runtime Error", "", TRACEBACK))
    login(STUDENT)
    body = run(client).get_json()
    assert body["status"] == "Runtime Error"
    assert body["stderr"] == TRACEBACK.replace('"script.py"', '"solution.py"')
    assert "EOFError: EOF when reading a line" in body["stderr"]


def test_run_tests_rows_also_show_the_real_error(client, login, world, monkeypatch):
    set_now(monkeypatch, DURING)
    calls = []
    monkeypatch.setattr(run_api, "run_tests",
                        fake_sandbox(calls, "Runtime Error", "", TRACEBACK))
    login(STUDENT)
    body = run(client, session_id=world["session"], samples=True,
               question_id=world["question"]).get_json()
    assert all('File "solution.py", line 1' in row["stderr"] for row in body["results"])


# ---------------------------------------------------------------- rate limit
def test_the_eleventh_run_in_a_minute_is_429(client, login, sandbox):
    login(STUDENT)
    for _ in range(10):
        assert run(client).status_code == 200
    response = run(client)
    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) >= 1
    assert "Too many runs" in response.get_json()["message"]
    assert len(sandbox) == 10                         # the refused run never reached Judge0


def test_the_limit_comes_from_the_config(app, client, login, sandbox):
    app.config["RUN_LIMIT_PER_MINUTE"] = 2
    login(STUDENT)
    assert run(client).status_code == 200
    assert run(client).status_code == 200
    assert run(client).status_code == 429


def test_invalid_runs_do_not_use_up_the_limit(app, client, login, sandbox):
    app.config["RUN_LIMIT_PER_MINUTE"] = 1
    login(STUDENT)
    for _ in range(3):
        assert client.post("/api/student/run", json={"code": "  "}).status_code == 400
    assert run(client).status_code == 200


def test_limiter_allows_again_after_the_window():
    moment = [0.0]
    limiter = RateLimiter(limit=2, window=60, clock=lambda: moment[0])
    assert limiter.hit("s") == 0
    moment[0] = 10
    assert limiter.hit("s") == 0
    moment[0] = 20
    assert limiter.hit("s") == 40                     # the first run frees up at 60
    assert limiter.hit("other") == 0                  # each student has their own count
    moment[0] = 60
    assert limiter.hit("s") == 0

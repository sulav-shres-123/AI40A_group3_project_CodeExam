"""Run a student's code in the Judge0 sandbox for the exam editor (US-21, US-15).

This is the "Run sample tests" button, and the fallback for "Run code". Run code normally
runs in the student's browser (app/static/js/python_console.js) and only comes here when the
browser can't run Python. Here the program runs once, start to finish, with the input given
up front, and the real output comes back afterwards: stdout exactly as printed, and the real
Python error (traceback) when it fails. Nothing here is graded or saved; grading of every
hidden test is queued at submit and done by the background worker (US-20).

POST /api/student/run with JSON:
- code          the student's program (required)
- session_id    the exam session. When given, the server checks it is the student's own
                active session before the deadline (403/404/409 otherwise), so Run stops
                when time is up. Without it, Run works like practice mode.
- Run code:     stdin (optional), expected_output (optional, compares when given)
- Sample tests: samples = true and question_id. The server loads the question's visible
                sample tests itself and runs them all in one go. Hidden tests are never
                run or returned here.

Each student may use this RUN_LIMIT_PER_MINUTE times a minute; more gets 429.
Only Python is supported for now, so the language comes from the config, not the client.
"""
from flask import current_app

from app.controllers.base_controller import BaseController
from app.models.question import Question
from app.models.test_case import TestCase as SampleTest
from app.services.judge0_client import Judge0Error, Judge0Unavailable
from app.services.rate_limit import limiter_for
from app.services.sandbox import TestCase, run_tests

MAX_CODE = 20000
MAX_STDIN = 20000
SANDBOX_FILE = "script.py"      # the name Judge0 gives the student's program
STUDENT_FILE = "solution.py"    # the name the student sees in the editor and the console


def student_stderr(stderr):
    """The real error output, with Judge0's file name replaced by the one the student sees
    (File "script.py", line 3 -> File "solution.py", line 3). Nothing else is changed."""
    if not stderr:
        return stderr
    return stderr.replace(f'"{SANDBOX_FILE}"', f'"{STUDENT_FILE}"')


def result_dict(result):
    return {
        "status": result.status,
        "stdout": result.stdout,
        "stderr": student_stderr(result.stderr),
        "time_ms": result.time_ms,
        "memory_kb": result.memory_kb,
    }


class RunApiController(BaseController):
    def run(self):
        data, failure = self.json_body()
        if failure:
            return failure

        code = data.get("code")
        if not isinstance(code, str) or not code.strip():
            return self.error("Write some code first.", fields={"code": "This field is required."})
        if len(code) > MAX_CODE:
            return self.error(f"Code must be {MAX_CODE} characters or fewer.",
                              fields={"code": "Too long."})

        session = None
        if data.get("session_id") is not None:
            session_id = _whole_number(data.get("session_id"))
            if session_id is None:
                return self.error("session_id must be a number.",
                                  fields={"session_id": "Must be a number."})
            session, failure = self.active_session(session_id)
            if failure:
                return failure          # 404 / 403 / 409 "Time is up." -- nothing is run

        if data.get("samples") is True:
            return self._run_samples(code, session, data.get("question_id"))
        return self._run_once(code, data)

    # ------------------------------------------------------------------ Run code
    def _run_once(self, code, data):
        stdin = data.get("stdin") or ""
        if not isinstance(stdin, str):
            return self.error("Input must be text.", fields={"stdin": "Must be text."})
        if len(stdin) > MAX_STDIN:
            return self.error(f"Input must be {MAX_STDIN} characters or fewer.",
                              fields={"stdin": "Too long."})

        expected = data.get("expected_output")
        if expected is not None and not isinstance(expected, str):
            return self.error("Expected output must be text.",
                              fields={"expected_output": "Must be text."})
        if not expected:
            expected = None                     # None = just run it, no output comparison

        refused = self._refuse_if_too_many()
        if refused:
            return refused

        results, failure = self._sandbox(code, [TestCase(id=1, stdin=stdin,
                                                         expected_output=expected)])
        if failure:
            return failure
        body = result_dict(results[0])
        body["stdin"] = stdin
        return self.ok(body)

    # ------------------------------------------------------------------ Run tests
    def _run_samples(self, code, session, question_id):
        if session is None:
            return self.error("Running the sample tests needs your exam session.",
                              fields={"session_id": "This field is required."})
        question_id = _whole_number(question_id)
        if question_id is None:
            return self.error("question_id must be a number.",
                              fields={"question_id": "Must be a number."})
        question = Question.find_by_id(question_id)
        if question is None or question.exam_id != session.exam_id:
            return self.error("Question not found.", status=404)

        samples = SampleTest.visible_for_question(question.id)     # never the hidden ones
        if not samples:
            return self.error("This question has no sample tests to run.")

        refused = self._refuse_if_too_many()
        if refused:
            return refused

        tests = [TestCase(id=sample.id, stdin=sample.stdin or "",
                          expected_output=sample.expected_stdout or "")
                 for sample in samples]
        results, failure = self._sandbox(code, tests)
        if failure:
            return failure

        by_id = {result.test_case_id: result for result in results}
        rows = []
        for number, sample in enumerate(samples, start=1):
            row = result_dict(by_id[sample.id])
            row.update({"test_id": sample.id, "number": number,
                        "stdin": sample.stdin or "", "expected_output": sample.expected_stdout or ""})
            rows.append(row)
        return self.ok({
            "results": rows,
            "passed": sum(1 for row in rows if row["status"] == "Accepted"),
            "total": len(rows),
        })

    # ------------------------------------------------------------------ shared
    def _refuse_if_too_many(self):
        limit = current_app.config.get("RUN_LIMIT_PER_MINUTE", 10)
        wait = limiter_for(current_app, "run", limit).hit(self.current_user.id)
        if not wait:
            return None
        response, status = self.error(f"Too many runs. Wait {wait} seconds and try again.",
                                      status=429)
        response.headers["Retry-After"] = str(wait)
        return response, status

    def _sandbox(self, code, tests):
        try:
            return run_tests(code, tests), None
        except Judge0Unavailable:
            # A system fault: the student's code is fine, the sandbox just isn't reachable.
            return None, self.error(
                "Could not run the code: the sandbox is not available right now.", status=503)
        except Judge0Error as exc:
            return None, self.error(str(exc), status=502)


def _whole_number(value):
    """A positive whole number from JSON (5 or "5"), else None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip()) or None
    return None

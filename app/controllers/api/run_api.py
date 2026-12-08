"""Run a student's code in the Judge0 sandbox for the exam editor (US-21).

This is the interactive "Run code" button: one ad-hoc run with the student's own code.
Full grading (every hidden test) is queued and handled by the background worker (US-20).
Only Python is supported for now, so the language comes from the config, not the client.
"""
from app.controllers.base_controller import BaseController
from app.services.judge0_client import Judge0Error, Judge0Unavailable
from app.services.sandbox import TestCase, run_tests

MAX_CODE = 20000
MAX_STDIN = 20000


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

        test = TestCase(id=1, stdin=stdin, expected_output=expected)
        try:
            result = run_tests(code, [test])[0]
        except Judge0Unavailable:
            # A system fault: the student's code is fine, the sandbox just isn't reachable.
            return self.error("Could not run the code: the sandbox is not available right now.",
                              status=503)
        except Judge0Error as exc:
            return self.error(str(exc), status=502)

        return self.ok({
            "status": result.status,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "time_ms": result.time_ms,
            "memory_kb": result.memory_kb,
        })

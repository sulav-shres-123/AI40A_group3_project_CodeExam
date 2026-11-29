"""Admin pages. For now only the Sandbox check page (US-21), to try programs in Judge0 by hand.

This is a diagnostic tool for admins and testers. Student code is never run from a request like this:
submissions are written as "queued" and the background worker grades them (US-20).
"""
from flask import current_app, request

from app.controllers.base_controller import BaseController
from app.services.judge0_client import Judge0Client, Judge0Error
from app.services.sandbox import Limits, TestCase, run_tests

MAX_CODE_CHARS = 20_000
DEFAULT_CODE = "a, b = map(int, input().split())\nprint(a + b)\n"


class AdminController(BaseController):
    def sandbox_check(self):
        cfg = current_app.config
        form = {
            "code": request.form.get("code", DEFAULT_CODE),
            "stdin": request.form.get("stdin", "2 3\n"),
            "expected": request.form.get("expected", "5"),
        }
        result, error = None, None

        if request.method == "POST":
            if not form["code"].strip():
                error = "Write some code first."
            elif len(form["code"]) > MAX_CODE_CHARS:
                error = f"Code is too long (max {MAX_CODE_CHARS:,} characters)."
            else:
                expected = form["expected"] if form["expected"].strip() else None
                try:
                    result = run_tests(form["code"], [TestCase("manual", form["stdin"], expected)])[0]
                except Judge0Error as problem:
                    error = f"Could not run the code: {problem}"

        return self.render(
            "admin/sandbox.html",
            form=form, result=result, error=error,
            judge0_alive=Judge0Client.from_config(cfg).is_alive(),
            judge0_url=cfg["JUDGE0_URL"],
            limits=Limits.from_config(cfg),
        )

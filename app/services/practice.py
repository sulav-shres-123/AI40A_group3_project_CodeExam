"""Grade one practice attempt in the Judge0 sandbox (US-30).

Practice attempts are not queued and never touch the submissions table: the student is
waiting for the result, so the request runs every test synchronously.
"""
from app.models.test_case import TestCase
from app.services.sandbox import TestCase as SandboxCase, run_tests


def grade(question, code):
    """Return (test_cases, results); test_cases is None when the question has no tests."""
    tests = TestCase.all_for_question(question.id)
    if not tests:
        return None, []
    results = run_tests(code, [
        SandboxCase(id=test.id, stdin=test.stdin, expected_output=test.expected_stdout)
        for test in tests
    ])
    return tests, results

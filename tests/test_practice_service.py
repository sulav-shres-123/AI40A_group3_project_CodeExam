"""Practice grading service tests (US-30). The Judge0 call is faked."""
from app.models.question import Question
from app.models.test_case import TestCase as Case
from app.services import practice


def _question(app):
    with app.app_context():
        question = Question.create(
            exam_id=None, author_id=None, title="Add Two Numbers",
            statement="Print the sum.", position=1)
        Case.create(question.id, "2 3\n", "5\n", is_hidden=False)
        Case.create(question.id, "4 5\n", "9\n", is_hidden=True)
        return question


def test_grade_returns_no_tests_without_calling_the_sandbox(app, monkeypatch):
    with app.app_context():
        question = Question.create(
            exam_id=None, author_id=None, title="No Tests",
            statement="Nothing yet.", position=1)

    called = {"n": 0}

    def fake_run_tests(*args, **kwargs):
        called["n"] += 1
        return []

    monkeypatch.setattr(practice, "run_tests", fake_run_tests)
    with app.app_context():
        tests, results = practice.grade(question, "print(1)")
    assert tests is None
    assert results == []
    assert called["n"] == 0


def test_grade_sends_every_test_to_the_sandbox_in_order(app, monkeypatch):
    question = _question(app)
    calls = []

    def fake_run_tests(code, sandbox_tests):
        calls.append((code, sandbox_tests))
        return ["result-1", "result-2"]

    monkeypatch.setattr(practice, "run_tests", fake_run_tests)
    with app.app_context():
        tests, results = practice.grade(question, "print(5)")

    assert [test.is_hidden for test in tests] == [False, True]
    assert results == ["result-1", "result-2"]
    assert calls[0][0] == "print(5)"
    sandbox_tests = calls[0][1]
    assert [test.stdin for test in sandbox_tests] == ["2 3\n", "4 5\n"]
    assert [test.expected_output for test in sandbox_tests] == ["5\n", "9\n"]

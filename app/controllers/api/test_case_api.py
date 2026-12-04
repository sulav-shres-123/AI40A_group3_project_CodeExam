"""JSON endpoints for test cases (US-05 add visible sample tests).

Only the teacher who owns the question may author its tests. Student-facing
responses must use TestCase.visible_for_question() so hidden rows never leak.
"""
from flask import g, jsonify, request

from app.controllers.api.helpers import error, parse_number
from app.models.exam import Exam
from app.models.question import Question
from app.models.test_case import TestCase

MAX_WEIGHT = 1000


def _owned_question(question_id):
    question = Question.find_by_id(question_id)
    if question is None:
        return None, error("Question not found.", status=404)
    exam = Exam.find_by_id(question.exam_id) if question.exam_id else None
    if exam is None:
        return None, error("Exam not found.", status=404)
    if not exam.is_owned_by(g.user):
        return None, error("You do not have access to this question.", status=403)
    return question, None


def _owned_test(test_id):
    test = TestCase.find_by_id(test_id)
    if test is None:
        return None, error("Test case not found.", status=404)
    question, failure = _owned_question(test.question_id)
    if failure:
        return None, failure
    return test, None


def _boolean(value, field):
    if isinstance(value, bool):
        return value, None
    if value in (0, 1):
        return bool(value), None
    return None, f"{field} must be true or false."


def _read_fields(data, *, partial=False):
    values, errors = {}, {}

    for field in ("stdin", "expected_stdout"):
        if field not in data:
            if not partial:
                values[field] = ""
            continue
        value = data[field]
        if not isinstance(value, str):
            errors[field] = "Must be text."
        else:
            values[field] = value

    if "is_hidden" in data:
        hidden, message = _boolean(data["is_hidden"], "is_hidden")
        if message:
            errors["is_hidden"] = message
        else:
            values["is_hidden"] = hidden

    if "weight" in data or not partial:
        weight, message = parse_number(data.get("weight", 1), "weight",
                                       minimum=0, maximum=MAX_WEIGHT)
        if message:
            errors["weight"] = message
        elif weight <= 0:
            errors["weight"] = "weight must be greater than 0."
        else:
            values["weight"] = weight

    if "position" in data:
        position, message = parse_number(data["position"], "position", integer=True, minimum=1)
        if message:
            errors["position"] = message
        else:
            values["position"] = position

    return values, errors


class TestCaseApiController:
    def create(self, question_id):
        question, failure = _owned_question(question_id)
        if failure:
            return failure

        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return error("Send a JSON object.")
        values, errors = _read_fields(data)
        if not errors and not values.get("stdin", "").strip() \
                and not values.get("expected_stdout", "").strip():
            errors["stdin"] = "A test case needs an input or an expected output."
        if errors:
            return error("Please fix the highlighted fields.", fields=errors)

        test = TestCase.create(
            question_id=question.id,
            stdin=values.get("stdin", ""),
            expected_stdout=values.get("expected_stdout", ""),
            is_hidden=values.get("is_hidden", False),   # visible by default
            weight=values["weight"],
            position=values.get("position"),
        )
        response = jsonify(test.to_dict())
        response.status_code = 201
        return response

    def update(self, test_id):
        test, failure = _owned_test(test_id)
        if failure:
            return failure

        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return error("Send a JSON object.")
        values, errors = _read_fields(data, partial=True)
        if errors:
            return error("Please fix the highlighted fields.", fields=errors)
        if not values:
            return error("Send at least one field to change.")

        stdin = values.get("stdin", test.stdin)
        expected = values.get("expected_stdout", test.expected_stdout)
        if not stdin.strip() and not expected.strip():
            return error("A test case needs an input or an expected output.",
                         fields={"stdin": "A test case needs an input or an expected output."})

        updated = test.update(**values)
        return jsonify(updated.to_dict())

    def delete(self, test_id):
        test, failure = _owned_test(test_id)
        if failure:
            return failure
        TestCase.delete(test.id)
        return "", 204

    def list(self, question_id):
        question, failure = _owned_question(question_id)
        if failure:
            return failure
        return jsonify([test.to_dict() for test in TestCase.all_for_question(question.id)])

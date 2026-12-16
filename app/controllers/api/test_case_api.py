"""JSON endpoints for test cases (US-05 add visible sample tests).

Only the teacher who owns the question may author its tests. Student-facing
responses must use TestCase.visible_for_question() so hidden rows never leak.
The ownership checks (owned_question, owned_test) come from ExamContentController;
replies come from BaseController.

Once a student has started the exam, tests can't be added, changed or deleted (409).
"""
from app.controllers.api.exam_content_controller import ExamContentController
from app.controllers.api.helpers import parse_number
from app.models.test_case import TestCase

MAX_WEIGHT = 1000
NEEDS_INPUT_OR_OUTPUT = "A test case needs an input or an expected output."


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


def _changes(test, values):
    """The fields in values that differ from what the test already has."""
    def differs(field, new):
        old = getattr(test, field)
        if field == "is_hidden":
            return bool(new) != bool(old)
        if field in ("weight", "position"):
            return float(new) != float(old)
        return new != old
    return [field for field, new in values.items() if differs(field, new)]


class TestCaseApiController(ExamContentController):
    def create(self, question_id):
        question, failure = self.owned_question(question_id)
        if failure:
            return failure
        failure = self.refuse_if_started(question.exam_id, "test")
        if failure:
            return failure

        data, failure = self.json_body()
        if failure:
            return failure
        values, errors = _read_fields(data)
        if not errors and not values.get("stdin", "").strip() \
                and not values.get("expected_stdout", "").strip():
            errors["stdin"] = NEEDS_INPUT_OR_OUTPUT
        if errors:
            return self.invalid(errors)

        test = TestCase.create(
            question_id=question.id,
            stdin=values.get("stdin", ""),
            expected_stdout=values.get("expected_stdout", ""),
            is_hidden=values.get("is_hidden", False),   # visible by default
            weight=values["weight"],
            position=values.get("position"),
        )
        return self.created(test.to_dict())

    def update(self, test_id):
        test, failure = self.owned_test(test_id)
        if failure:
            return failure

        data, failure = self.json_body()
        if failure:
            return failure
        values, errors = _read_fields(data, partial=True)
        if errors:
            return self.invalid(errors)
        if not values:
            return self.error("Send at least one field to change.")

        stdin = values.get("stdin", test.stdin)
        expected = values.get("expected_stdout", test.expected_stdout)
        if not stdin.strip() and not expected.strip():
            return self.error(NEEDS_INPUT_OR_OUTPUT, fields={"stdin": NEEDS_INPUT_OR_OUTPUT})

        # The dashboard re-sends every test when a question is saved: an unchanged test
        # is not an edit, so it is fine even after students have started.
        if not _changes(test, values):
            return self.ok(test.to_dict())
        failure = self.refuse_if_question_started(test.question_id, "test")
        if failure:
            return failure
        return self.ok(test.update(**values).to_dict())

    def delete(self, test_id):
        test, failure = self.owned_test(test_id)
        if failure:
            return failure
        failure = self.refuse_if_question_started(test.question_id, "test")
        if failure:
            return failure
        TestCase.delete(test.id)
        return self.no_content()

    def list(self, question_id):
        question, failure = self.owned_question(question_id)
        if failure:
            return failure
        return self.ok([test.to_dict() for test in TestCase.all_for_question(question.id)])

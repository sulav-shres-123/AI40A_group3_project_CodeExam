"""JSON endpoints for questions (US-04 add, edit and delete questions).

Questions always belong to an exam, and only the teacher who owns that exam may
change them. The ownership checks (owned_exam, owned_question) come from
ExamContentController; replies come from BaseController.

Once a student has started the exam, questions can't be added or deleted and their
grading fields lock (409); the text stays editable. Deleting renumbers the rest.
"""
from app.controllers.api.exam_content_controller import FIELD_LOCKED_MESSAGE, ExamContentController
from app.controllers.api.helpers import parse_number
from app.models.question import Question
from app.models.test_case import TestCase

MAX_TITLE = 255
MAX_TOPIC = 120
DEFAULT_TOPIC = "General"
DEFAULT_DIFFICULTY = "Medium"
# Once a student has started the exam these would change grading, so they lock.
# The text (title, statement, starter code) stays editable, e.g. to fix a typo.
LOCKED_AFTER_START = ("points", "cpu_limit", "memory_limit", "position")
DEFAULT_POINTS = 10
DEFAULT_CPU_LIMIT = 1.0          # seconds
DEFAULT_MEMORY_LIMIT = 262144    # KiB (256 MiB)
MAX_PRACTICE_TESTS = 100


def _read_practice_tests(data):
    """Validate the optional test cases of a teacher-authored practice question (US-30)."""
    raw_tests = data.get("tests")
    if not isinstance(raw_tests, list) or not raw_tests:
        return None, {"tests": "Add at least one test case."}
    if len(raw_tests) > MAX_PRACTICE_TESTS:
        return None, {"tests": f"Add no more than {MAX_PRACTICE_TESTS} test cases."}

    tests, errors = [], {}
    for index, raw in enumerate(raw_tests):
        if not isinstance(raw, dict):
            errors[f"tests.{index}"] = "Each test case must be an object."
            continue
        stdin = raw.get("stdin", "")
        expected = raw.get("expected_stdout", "")
        if not isinstance(stdin, str):
            errors[f"tests.{index}.stdin"] = "Must be text."
        if not isinstance(expected, str):
            errors[f"tests.{index}.expected_stdout"] = "Must be text."
        if isinstance(stdin, str) and isinstance(expected, str) \
                and not stdin.strip() and not expected.strip():
            errors[f"tests.{index}.stdin"] = "A test case needs an input or an expected output."
        hidden = raw.get("is_hidden", False)
        if not isinstance(hidden, bool) and hidden not in (0, 1):
            errors[f"tests.{index}.is_hidden"] = "Must be true or false."
        tests.append({
            "stdin": stdin if isinstance(stdin, str) else "",
            "expected_stdout": expected if isinstance(expected, str) else "",
            "is_hidden": bool(hidden),
        })
    return (tests, None) if not errors else (None, errors)


def _positive(value, field, *, integer=False, maximum=None):
    number, message = parse_number(value, field, integer=integer, minimum=0, maximum=maximum)
    if message:
        return None, message
    if number <= 0:
        return None, f"{field} must be greater than 0."
    return number, None


def _read_question_fields(data, *, partial=False):
    """Validate JSON into model values. Returns (values, errors)."""
    values, errors = {}, {}

    for field in ("title", "statement", "starter_code"):
        if field not in data:
            if field in ("title", "statement") and not partial:
                errors[field] = "This field is required."
            continue
        value = data[field]
        if not isinstance(value, str):
            errors[field] = "Must be text."
        elif field != "starter_code" and not value.strip():
            errors[field] = "Must not be empty."
        elif field == "title" and len(value.strip()) > MAX_TITLE:
            errors[field] = f"Must be {MAX_TITLE} characters or fewer."
        else:
            values[field] = value.strip() if field != "starter_code" else value

    if "topic" in data or not partial:
        topic = data.get("topic", DEFAULT_TOPIC)
        if not isinstance(topic, str):
            errors["topic"] = "Must be text."
        elif len(topic.strip()) > MAX_TOPIC:
            errors["topic"] = f"Must be {MAX_TOPIC} characters or fewer."
        else:
            values["topic"] = topic.strip() or DEFAULT_TOPIC

    if "difficulty" in data or not partial:
        difficulty = data.get("difficulty", DEFAULT_DIFFICULTY)
        if not isinstance(difficulty, str) or difficulty.strip() not in Question.DIFFICULTIES:
            errors["difficulty"] = "Must be one of: Easy, Medium, Hard."
        else:
            values["difficulty"] = difficulty.strip()

    if "points" in data or not partial:
        points, message = _positive(data.get("points", DEFAULT_POINTS), "points", integer=True,
                                    maximum=1000)
        if message:
            errors["points"] = message
        else:
            values["points"] = points

    if "cpu_limit" in data or not partial:
        cpu, message = _positive(data.get("cpu_limit", DEFAULT_CPU_LIMIT), "cpu_limit",
                                 maximum=60)
        if message:
            errors["cpu_limit"] = message
        else:
            values["cpu_limit"] = cpu

    if "memory_limit" in data or not partial:
        memory, message = _positive(data.get("memory_limit", DEFAULT_MEMORY_LIMIT),
                                    "memory_limit", integer=True, maximum=1048576)
        if message:
            errors["memory_limit"] = message
        else:
            values["memory_limit"] = memory

    if "position" in data:
        position, message = parse_number(data["position"], "position", integer=True, minimum=1)
        if message:
            errors["position"] = message
        else:
            values["position"] = position

    return values, errors


class QuestionApiController(ExamContentController):
    def create(self, exam_id):
        exam, failure = self.owned_exam(exam_id)
        if failure:
            return failure
        failure = self.refuse_if_started(exam.id, "exam")
        if failure:
            return failure

        data, failure = self.json_body()
        if failure:
            return failure
        values, errors = _read_question_fields(data)
        if errors:
            return self.invalid(errors)

        question = Question.create(
            exam_id=exam.id,
            author_id=self.current_user.id,
            title=values["title"],
            statement=values["statement"],
            starter_code=values.get("starter_code", ""),
            points=values["points"],
            cpu_limit=values["cpu_limit"],
            memory_limit=values["memory_limit"],
            position=values.get("position"),
            topic=values["topic"],
            difficulty=values["difficulty"],
        )
        return self.created(question.to_dict())

    def list_practice(self):
        """Teacher authoring: the current teacher's own exam-less practice questions (US-30)."""
        questions = Question.list_authored_practice(self.current_user.id)
        return self.ok({"questions": [
            dict(question.to_dict(),
                 tests=[test.to_dict() for test in TestCase.all_for_question(question.id)])
            for question in questions
        ]})

    def create_practice(self):
        """Teacher authoring: create an exam-less practice question with test cases (US-30)."""
        data, failure = self.json_body()
        if failure:
            return failure
        values, errors = _read_question_fields(data)
        tests, test_errors = _read_practice_tests(data)
        if test_errors:
            errors.update(test_errors)
        if errors:
            return self.invalid(errors)

        with self.transaction():
            question = Question.create(
                exam_id=None,
                author_id=self.current_user.id,
                title=values["title"],
                statement=values["statement"],
                starter_code=values.get("starter_code", ""),
                points=values["points"],
                cpu_limit=values["cpu_limit"],
                memory_limit=values["memory_limit"],
                topic=values["topic"],
                difficulty=values["difficulty"],
                source="teacher",
            )
            saved_tests = [
                TestCase.create(question.id, test["stdin"], test["expected_stdout"],
                                is_hidden=test["is_hidden"])
                for test in tests
            ]
        created = question.to_dict()
        created["tests"] = [test.to_dict() for test in saved_tests]
        return self.created(created)

    def update(self, question_id):
        question, failure = self.owned_question(question_id)
        if failure:
            return failure

        data, failure = self.json_body()
        if failure:
            return failure
        values, errors = _read_question_fields(data, partial=True)
        if errors:
            return self.invalid(errors)
        if not values:
            return self.error("Send at least one field to change.")

        # The dashboard sends every field on save, so only a real change is refused.
        changed = [field for field in LOCKED_AFTER_START
                   if field in values and float(values[field]) != float(getattr(question, field))]
        if changed and self.refuse_if_started(question.exam_id, changed[0]):
            return self.error(FIELD_LOCKED_MESSAGE, status=409,
                              fields={field: FIELD_LOCKED_MESSAGE for field in changed})

        return self.ok(question.update(**values).to_dict())

    def delete(self, question_id):
        question, failure = self.owned_question(question_id)
        if failure:
            return failure
        failure = self.refuse_if_started(question.exam_id, "question")
        if failure:
            return failure
        Question.delete_and_renumber(question.id, question.exam_id)
        return self.no_content()

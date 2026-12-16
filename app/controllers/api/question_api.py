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

MAX_TITLE = 255
# Once a student has started the exam these would change grading, so they lock.
# The text (title, statement, starter code) stays editable, e.g. to fix a typo.
LOCKED_AFTER_START = ("points", "cpu_limit", "memory_limit", "position")
DEFAULT_POINTS = 10
DEFAULT_CPU_LIMIT = 1.0          # seconds
DEFAULT_MEMORY_LIMIT = 262144    # KiB (256 MiB)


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
        )
        return self.created(question.to_dict())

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

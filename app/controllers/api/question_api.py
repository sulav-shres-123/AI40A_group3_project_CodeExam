"""JSON endpoints for questions (US-04 add, edit and delete questions).

Questions always belong to an exam, and only the teacher who owns that exam may
change them.
"""
from flask import g, jsonify, request

from app.controllers.api.helpers import error, parse_number
from app.models.exam import Exam
from app.models.question import Question

MAX_TITLE = 255
DEFAULT_POINTS = 10
DEFAULT_CPU_LIMIT = 1.0          # seconds
DEFAULT_MEMORY_LIMIT = 262144    # KiB (256 MiB)


def _owned_exam(exam_id):
    exam = Exam.find_by_id(exam_id)
    if exam is None:
        return None, error("Exam not found.", status=404)
    if not exam.is_owned_by(g.user):
        return None, error("You do not have access to this exam.", status=403)
    return exam, None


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
        points, message = _positive(data.get("points", DEFAULT_POINTS), "points", maximum=1000)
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


class QuestionApiController:
    def create(self, exam_id):
        exam, failure = _owned_exam(exam_id)
        if failure:
            return failure

        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return error("Send a JSON object.")
        values, errors = _read_question_fields(data)
        if errors:
            return error("Please fix the highlighted fields.", fields=errors)

        question = Question.create(
            exam_id=exam.id,
            author_id=g.user.id,
            title=values["title"],
            statement=values["statement"],
            starter_code=values.get("starter_code", ""),
            points=values["points"],
            cpu_limit=values["cpu_limit"],
            memory_limit=values["memory_limit"],
            position=values.get("position"),
        )
        response = jsonify(question.to_dict())
        response.status_code = 201
        return response

    def update(self, question_id):
        question, failure = _owned_question(question_id)
        if failure:
            return failure

        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return error("Send a JSON object.")
        values, errors = _read_question_fields(data, partial=True)
        if errors:
            return error("Please fix the highlighted fields.", fields=errors)
        if not values:
            return error("Send at least one field to change.")

        updated = question.update(**values)
        return jsonify(updated.to_dict())

    def delete(self, question_id):
        question, failure = _owned_question(question_id)
        if failure:
            return failure
        Question.delete(question.id)
        return "", 204

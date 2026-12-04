"""JSON endpoints for exams (US-02 create exam, US-03 view/edit/archive/delete).

Only teachers may manage exams, and a new exam always starts as a draft.
"""
from flask import g, jsonify, request

from app.controllers.api.helpers import error, parse_datetime, parse_number
from app.models.exam import Exam
from app.models.question import Question

MAX_TITLE = 255
MAX_LANGUAGE = 50

# Once a student has started the exam these can no longer change; only the title can.
LOCKED_AFTER_START = ("duration_minutes", "opens_at", "closes_at")


def _owned_exam(exam_id):
    exam = Exam.find_by_id(exam_id)
    if exam is None:
        return None, error("Exam not found.", status=404)
    if not exam.is_owned_by(g.user):
        return None, error("You do not have access to this exam.", status=403)
    return exam, None


class ExamApiController:
    def show(self, exam_id):
        exam, failure = _owned_exam(exam_id)
        if failure:
            return failure
        started = exam.has_started()
        body = exam.to_dict()
        body["questions"] = [question.to_dict() for question in Question.list_for_exam(exam.id)]
        body["can_delete"] = not started
        body["locked_fields"] = list(LOCKED_AFTER_START) if started else []
        return jsonify(body)
    def create(self):
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            return error("Send a JSON object.")

        title = data.get("title")
        if not isinstance(title, str) or not title.strip():
            return error("A title is required.", fields={"title": "A title is required."})
        title = title.strip()
        if len(title) > MAX_TITLE:
            return error(f"The title must be {MAX_TITLE} characters or fewer.",
                         fields={"title": "Too long."})

        duration, message = parse_number(data.get("duration_minutes"), "duration_minutes",
                                         integer=True, minimum=1, maximum=1440)
        if message:
            return error(message, fields={"duration_minutes": message})

        language = data.get("language", "python")
        if not isinstance(language, str) or not language.strip():
            return error("language must be a non-empty string.",
                         fields={"language": "Required."})
        language = language.strip().lower()
        if len(language) > MAX_LANGUAGE:
            return error(f"language must be {MAX_LANGUAGE} characters or fewer.",
                         fields={"language": "Too long."})

        opens_at, message = parse_datetime(data.get("opens_at"), "opens_at")
        if message:
            return error(message, fields={"opens_at": message})
        closes_at, message = parse_datetime(data.get("closes_at"), "closes_at")
        if message:
            return error(message, fields={"closes_at": message})
        if opens_at and closes_at and closes_at <= opens_at:
            return error("closes_at must be after opens_at.",
                         fields={"closes_at": "Must be after opens_at."})

        exam = Exam.create(
            teacher_id=g.user.id,
            title=title,
            duration_minutes=duration,
            language=language,
            opens_at=opens_at,
            closes_at=closes_at,
            status="draft",          # US-02: new exams are drafts until published
        )
        response = jsonify(exam.to_dict())
        response.status_code = 201
        return response

"""JSON endpoints for exams (US-02 create exam).

Only teachers may create exams, and a new exam always starts as a draft.
"""
from flask import g, jsonify, request

from app.controllers.api.helpers import error, parse_datetime, parse_number
from app.models.exam import Exam

MAX_TITLE = 255
MAX_LANGUAGE = 50


class ExamApiController:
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

"""JSON endpoints for exams (US-02 create exam, US-03 view/edit/archive/delete,
US-08 assign classes and publish/unpublish).

Only teachers may manage exams, and a new exam always starts as a draft.
"""
import pymysql
from flask import g, jsonify, request

from app.controllers.api.helpers import error, parse_datetime, parse_number
from app.database import get_db
from app.models.audit_log import AuditLog
from app.models.exam import Exam
from app.models.question import Question
from app.models.school_class import SchoolClass

MAX_TITLE = 255
MAX_LANGUAGE = 50

# Once a student has started the exam these can no longer change; only the title can.
LOCKED_AFTER_START = ("duration_minutes", "opens_at", "closes_at")
STARTED_MESSAGE = "Students have started this exam. Archive it instead."
CLASSES_LOCKED_MESSAGE = "Students have started this exam; its classes can no longer change."


def _owned_exam(exam_id):
    exam = Exam.find_by_id(exam_id)
    if exam is None:
        return None, error("Exam not found.", status=404)
    if not exam.is_owned_by(g.user):
        return None, error("You do not have access to this exam.", status=403)
    return exam, None


def _invalid(message, field, field_message=None):
    return None, (message, {field: field_message or message})


def _read_exam_fields(data, *, partial=False, current=None):
    """Validate an exam JSON body into model values. Returns (values, failure).

    Without partial this is US-02's create validation: title and duration are required
    and language defaults to python. With partial only the fields that are present are
    read, so a PATCH can change one thing; current supplies the untouched dates for the
    open/close cross-check.
    """
    values = {}

    if not partial or "title" in data:
        title = data.get("title")
        if not isinstance(title, str) or not title.strip():
            return _invalid("A title is required.", "title")
        title = title.strip()
        if len(title) > MAX_TITLE:
            return _invalid(f"The title must be {MAX_TITLE} characters or fewer.",
                            "title", "Too long.")
        values["title"] = title

    if not partial or "duration_minutes" in data:
        duration, message = parse_number(data.get("duration_minutes"), "duration_minutes",
                                         integer=True, minimum=1, maximum=1440)
        if message:
            return _invalid(message, "duration_minutes")
        values["duration_minutes"] = duration

    if not partial:
        language = data.get("language", "python")
        if not isinstance(language, str) or not language.strip():
            return _invalid("language must be a non-empty string.", "language", "Required.")
        language = language.strip().lower()
        if len(language) > MAX_LANGUAGE:
            return _invalid(f"language must be {MAX_LANGUAGE} characters or fewer.",
                            "language", "Too long.")
        values["language"] = language

    if not partial or "opens_at" in data:
        opens_at, message = parse_datetime(data.get("opens_at"), "opens_at")
        if message:
            return _invalid(message, "opens_at")
        values["opens_at"] = opens_at

    if not partial or "closes_at" in data:
        closes_at, message = parse_datetime(data.get("closes_at"), "closes_at")
        if message:
            return _invalid(message, "closes_at")
        values["closes_at"] = closes_at

    if not partial or "opens_at" in values or "closes_at" in values:
        opens_at = values.get("opens_at", current.opens_at if current else None)
        closes_at = values.get("closes_at", current.closes_at if current else None)
        if opens_at and closes_at and closes_at <= opens_at:
            return _invalid("closes_at must be after opens_at.",
                            "closes_at", "Must be after opens_at.")

    return values, None


class ExamApiController:
    def list_exams(self):
        """My exams (US-10): every status except archived unless ?status=archived."""
        status = request.args.get("status")
        if status is not None and status not in Exam.STATUSES:
            message = "status must be one of: draft, published, closed, archived."
            return error(message, fields={"status": message})

        is_admin = g.user.role == "admin"
        items = Exam.list_overview(teacher_id=None if is_admin else g.user.id, status=status)
        if not is_admin:
            for item in items:
                item.pop("teacher_name", None)
        return jsonify(items)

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

        values, failure = _read_exam_fields(data)
        if failure:
            message, fields = failure
            return error(message, fields=fields)

        exam = Exam.create(
            teacher_id=g.user.id,
            title=values["title"],
            duration_minutes=values["duration_minutes"],
            language=values["language"],
            opens_at=values["opens_at"],
            closes_at=values["closes_at"],
            status="draft",          # US-02: new exams are drafts until published
        )
        response = jsonify(exam.to_dict())
        response.status_code = 201
        return response

    def update(self, exam_id):
        exam, failure = _owned_exam(exam_id)
        if failure:
            return failure

        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return error("Send a JSON object.")
        if not data:
            return error("Send at least one field to change.")

        if exam.has_started():
            for field in LOCKED_AFTER_START:
                if field in data:
                    message = "Students have started this exam; this field can no longer change."
                    return error(message, status=409, fields={field: message})

        values, failure = _read_exam_fields(data, partial=True, current=exam)
        if failure:
            message, fields = failure
            return error(message, fields=fields)
        if not values:
            return error("Send at least one field to change.")

        updated = exam.update(**values)
        return jsonify(updated.to_dict())

    def delete(self, exam_id):
        exam, failure = _owned_exam(exam_id)
        if failure:
            return failure
        if exam.has_started():
            return error(STARTED_MESSAGE, status=409, fields={"exam": STARTED_MESSAGE})
        try:
            Exam.delete(exam.id)
        except pymysql.err.IntegrityError:
            # A session was created between the check and the delete (exam_sessions RESTRICT).
            return error(STARTED_MESSAGE, status=409, fields={"exam": STARTED_MESSAGE})
        return "", 204

    def archive(self, exam_id):
        exam, failure = _owned_exam(exam_id)
        if failure:
            return failure
        return jsonify(exam.set_status("archived").to_dict())

    def unarchive(self, exam_id):
        exam, failure = _owned_exam(exam_id)
        if failure:
            return failure
        status = "closed" if exam.has_started() else "draft"
        return jsonify(exam.set_status(status).to_dict())

    def set_classes(self, exam_id):
        """Replace the classes this exam is assigned to (US-08)."""
        exam, failure = _owned_exam(exam_id)
        if failure:
            return failure

        data = request.get_json(silent=True)
        if not isinstance(data, dict) or not isinstance(data.get("class_ids"), list):
            message = "Send a JSON object with a class_ids list."
            return error(message, fields={"class_ids": message})

        class_ids = []
        for value in data["class_ids"]:
            number, message = parse_number(value, "class_ids", integer=True, minimum=1)
            if message:
                return error(message, fields={"class_ids": message})
            if number not in class_ids:              # duplicates are ignored
                class_ids.append(number)

        for class_id in class_ids:
            school_class = SchoolClass.find_by_id(class_id)
            if school_class is None:
                message = f"Class {class_id} not found."
                return error(message, fields={"class_ids": message})
            if school_class.teacher_id != g.user.id:
                return error("You do not have access to this class.", status=403)

        if exam.has_started():
            return error(CLASSES_LOCKED_MESSAGE, status=409,
                         fields={"class_ids": CLASSES_LOCKED_MESSAGE})

        with get_db().transaction():
            saved = exam.set_classes(class_ids)
            AuditLog.write(g.user.id, "exam.classes_set", "exam", exam.id,
                           {"class_ids": saved})
        return jsonify({"class_ids": saved})

    def publish_check(self, exam_id):
        """What still blocks publishing; creates nothing (US-08)."""
        exam, failure = _owned_exam(exam_id)
        if failure:
            return failure
        problems = exam.publish_problems()
        return jsonify({"can_publish": not problems, "problems": problems})

    def publish(self, exam_id):
        """draft -> published, only when publish_problems() is empty (US-08)."""
        exam, failure = _owned_exam(exam_id)
        if failure:
            return failure
        if exam.status != "draft":
            return error("Only a draft exam can be published.", status=409)

        problems = exam.publish_problems()
        if problems:
            message = "This exam can't be published yet."
            return jsonify({
                "error": "validation",
                "message": message,
                "fields": {"publish": message},
                "problems": problems,
            }), 409

        with get_db().transaction():
            exam = exam.set_status("published")
            AuditLog.write(g.user.id, "exam.published", "exam", exam.id,
                           {"status": "published"})
        return jsonify(exam.to_dict())

    def unpublish(self, exam_id):
        """published -> draft, only before any student has started (US-08)."""
        exam, failure = _owned_exam(exam_id)
        if failure:
            return failure
        if exam.status != "published":
            return error("Only a published exam can be unpublished.", status=409)
        if exam.has_started():
            message = "Students have started this exam; it can no longer be unpublished."
            return error(message, status=409, fields={"exam": message})

        with get_db().transaction():
            exam = exam.set_status("draft")
            AuditLog.write(g.user.id, "exam.unpublished", "exam", exam.id,
                           {"status": "draft"})
        return jsonify(exam.to_dict())

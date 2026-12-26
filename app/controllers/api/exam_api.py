"""JSON endpoints for exams (US-02 create exam, US-03 view/edit/archive/delete,
US-08 assign classes and publish/unpublish).

Only teachers may manage exams, and a new exam always starts as a draft.
The "is this my exam?" check (owned_exam) comes from ExamContentController; replies,
transactions and the audit row come from BaseController.
"""
import pymysql
from flask import request

from app.controllers.api.exam_content_controller import STARTED_MESSAGE, ExamContentController
from app.controllers.api.helpers import parse_datetime, parse_number
from app.models.exam import Exam
from app.models.question import Question
from app.models.school_class import SchoolClass
from app.services import clock

MAX_TITLE = 255
MAX_LANGUAGE = 50
MAX_INSTRUCTIONS = 2000
TAB_WARNING_CHOICES = (0, 2, 3, 5)     # the teacher form's options; 0 means never warn

# Once a student has started the exam these can no longer change; only the title can.
LOCKED_AFTER_START = ("duration_minutes", "opens_at", "closes_at")
CLASSES_LOCKED_MESSAGE = "Students have started this exam; its classes can no longer change."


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

    if not partial or "instructions" in data:
        instructions = data.get("instructions")
        if instructions is None:
            instructions = ""
        if not isinstance(instructions, str):
            return _invalid("instructions must be text.", "instructions")
        instructions = instructions.strip()
        if len(instructions) > MAX_INSTRUCTIONS:
            return _invalid(f"Instructions must be {MAX_INSTRUCTIONS} characters or fewer.",
                            "instructions", "Too long.")
        values["instructions"] = instructions or None

    if not partial or "tab_warning_after" in data:
        raw = data.get("tab_warning_after", 3)
        if isinstance(raw, bool) or raw not in TAB_WARNING_CHOICES:
            message = "tab_warning_after must be one of 0, 2, 3 or 5."
            return _invalid(message, "tab_warning_after")
        values["tab_warning_after"] = raw

    if not partial or "opens_at" in values or "closes_at" in values:
        opens_at = values.get("opens_at", current.opens_at if current else None)
        closes_at = values.get("closes_at", current.closes_at if current else None)
        if opens_at and closes_at and closes_at <= opens_at:
            return _invalid("closes_at must be after opens_at.",
                            "closes_at", "Must be after opens_at.")

    return values, None


class ExamApiController(ExamContentController):
    def list_exams(self):
        """My exams (US-10): every status except archived unless ?status=archived."""
        status = request.args.get("status")
        if status is not None and status not in Exam.STATUSES:
            message = "status must be one of: draft, published, closed, archived."
            return self.error(message, fields={"status": message})

        is_admin = self.is_admin
        items = Exam.list_overview(teacher_id=None if is_admin else self.current_user.id,
                                   status=status)
        # Read-only figures for the list: students in the exam's classes, started, submitted.
        from app.services.dashboard_data import exam_session_counts
        counts = exam_session_counts([item["id"] for item in items])
        for item in items:
            item["sessions"] = counts.get(item["id"], {"students": 0, "started": 0, "submitted": 0})
            if not is_admin:
                item.pop("teacher_name", None)
        return self.ok(items)

    def show(self, exam_id):
        exam, failure = self.owned_exam(exam_id)
        if failure:
            return failure
        started = exam.has_started()
        body = exam.to_dict()
        body["questions"] = [question.to_dict() for question in Question.list_for_exam(exam.id)]
        body["can_delete"] = not started
        body["locked_fields"] = list(LOCKED_AFTER_START) if started else []
        return self.ok(body)

    def create(self):
        data, failure = self.json_body(allow_empty=True)
        if failure:
            return failure

        values, failure = _read_exam_fields(data)
        if failure:
            message, fields = failure
            return self.error(message, fields=fields)

        exam = Exam.create(
            teacher_id=self.current_user.id,
            title=values["title"],
            duration_minutes=values["duration_minutes"],
            language=values["language"],
            opens_at=values["opens_at"],
            closes_at=values["closes_at"],
            status="draft",          # US-02: new exams are drafts until published
            instructions=values["instructions"],
            tab_warning_after=values["tab_warning_after"],
        )
        return self.created(exam.to_dict())

    def update(self, exam_id):
        exam, failure = self.owned_exam(exam_id)
        if failure:
            return failure

        data, failure = self.json_body()
        if failure:
            return failure
        if not data:
            return self.error("Send at least one field to change.")

        if exam.has_started():
            for field in LOCKED_AFTER_START:
                if field in data:
                    message = "Students have started this exam; this field can no longer change."
                    return self.error(message, status=409, fields={field: message})

        values, failure = _read_exam_fields(data, partial=True, current=exam)
        if failure:
            message, fields = failure
            return self.error(message, fields=fields)
        if not values:
            return self.error("Send at least one field to change.")

        return self.ok(exam.update(**values).to_dict())

    def delete(self, exam_id):
        exam, failure = self.owned_exam(exam_id)
        if failure:
            return failure
        if exam.has_started():
            return self.error(STARTED_MESSAGE, status=409, fields={"exam": STARTED_MESSAGE})
        try:
            Exam.delete(exam.id)
        except pymysql.err.IntegrityError:
            # A session was created between the check and the delete (exam_sessions RESTRICT).
            return self.error(STARTED_MESSAGE, status=409, fields={"exam": STARTED_MESSAGE})
        return self.no_content()

    def archive(self, exam_id):
        exam, failure = self.owned_exam(exam_id)
        if failure:
            return failure
        previous = exam.status
        with self.transaction():
            exam = exam.set_status("archived")
            self.audit("exam.archived", "exam", exam.id,
                       {"status": "archived", "previous_status": previous})
        return self.ok(exam.to_dict())

    def unarchive(self, exam_id):
        """Bring an archived exam back. Once students have started it goes back to published
        while its window is still open, so an archive by mistake doesn't end it for those who
        haven't started; after the window it is closed. Untouched exams go back to drafts."""
        exam, failure = self.owned_exam(exam_id)
        if failure:
            return failure
        if exam.status != "archived":
            return self.error("Only an archived exam can be unarchived.", status=409)
        if exam.has_started():
            window_open = exam.closes_at is None or clock.now() < exam.closes_at
            status = "published" if window_open else "closed"
        else:
            status = "draft"
        with self.transaction():
            exam = exam.set_status(status)
            self.audit("exam.unarchived", "exam", exam.id, {"status": status})
        return self.ok(exam.to_dict())

    def set_classes(self, exam_id):
        """Replace the classes this exam is assigned to (US-08)."""
        exam, failure = self.owned_exam(exam_id)
        if failure:
            return failure

        # Its own body check: the message also asks for the class_ids list.
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or not isinstance(data.get("class_ids"), list):
            message = "Send a JSON object with a class_ids list."
            return self.error(message, fields={"class_ids": message})

        class_ids = []
        for value in data["class_ids"]:
            number, message = parse_number(value, "class_ids", integer=True, minimum=1)
            if message:
                return self.error(message, fields={"class_ids": message})
            if number not in class_ids:              # duplicates are ignored
                class_ids.append(number)

        for class_id in class_ids:
            school_class = SchoolClass.find_by_id(class_id)
            if school_class is None:
                message = f"Class {class_id} not found."
                return self.error(message, fields={"class_ids": message})
            # Not is_owned_by(): here an admin must not pass, only the class's own teacher.
            if school_class.teacher_id != self.current_user.id:
                return self.error("You do not have access to this class.", status=403)

        if exam.has_started():
            return self.error(CLASSES_LOCKED_MESSAGE, status=409,
                              fields={"class_ids": CLASSES_LOCKED_MESSAGE})

        with self.transaction():
            saved = exam.set_classes(class_ids)
            self.audit("exam.classes_set", "exam", exam.id, {"class_ids": saved})
        return self.ok({"class_ids": saved})

    def publish_check(self, exam_id):
        """What still blocks publishing; creates nothing (US-08)."""
        exam, failure = self.owned_exam(exam_id)
        if failure:
            return failure
        problems = exam.publish_problems()
        return self.ok({"can_publish": not problems, "problems": problems})

    def publish(self, exam_id):
        """draft -> published, only when publish_problems() is empty (US-08)."""
        exam, failure = self.owned_exam(exam_id)
        if failure:
            return failure
        if exam.status != "draft":
            return self.error("Only a draft exam can be published.", status=409)

        problems = exam.publish_problems()
        if problems:
            message = "This exam can't be published yet."
            return self.ok({
                "error": "conflict",
                "message": message,
                "fields": {"publish": message},
                "problems": problems,
            }, status=409)

        with self.transaction():
            exam = exam.set_status("published")
            self.audit("exam.published", "exam", exam.id, {"status": "published"})
        return self.ok(exam.to_dict())

    def unpublish(self, exam_id):
        """published -> draft, only before any student has started (US-08)."""
        exam, failure = self.owned_exam(exam_id)
        if failure:
            return failure
        if exam.status != "published":
            return self.error("Only a published exam can be unpublished.", status=409)
        if exam.has_started():
            message = "Students have started this exam; it can no longer be unpublished."
            return self.error(message, status=409, fields={"exam": message})

        with self.transaction():
            exam = exam.set_status("draft")
            self.audit("exam.unpublished", "exam", exam.id, {"status": "draft"})
        return self.ok(exam.to_dict())

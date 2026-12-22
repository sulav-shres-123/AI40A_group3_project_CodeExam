"""Validation for teacher homework forms (US-58)."""
from app.controllers.api.helpers import parse_datetime
from app.models.question import Question
from app.models.school_class import SchoolClass

MAX_TITLE = 255


def _question_ids(form):
    values = []
    if hasattr(form, "getlist"):
        values = list(form.getlist("question_ids"))
        if not values:
            values = list(form.getlist("question_ids[]"))
    elif "question_ids" in form:
        raw = form.get("question_ids")
        values = raw if isinstance(raw, (list, tuple)) else [raw]
    ids = []
    for value in values:
        if value in (None, ""):
            continue
        try:
            number = int(value)
        except (TypeError, ValueError):
            return None
        if number not in ids:
            ids.append(number)
    return ids


def read_homework_form(form, teacher_id):
    """Return (values, errors) for creating or editing a homework assignment."""
    values = {
        "title": (form.get("title") or "").strip(),
        "class_id": form.get("class_id"),
        "due_at": None,
        "question_ids": [],
    }
    errors = []

    if not values["title"]:
        errors.append("Title is required.")
    elif len(values["title"]) > MAX_TITLE:
        errors.append(f"Title must be {MAX_TITLE} characters or fewer.")

    class_id = None
    raw_class = form.get("class_id")
    if raw_class not in (None, ""):
        try:
            class_id = int(raw_class)
        except (TypeError, ValueError):
            class_id = None
    school_class = SchoolClass.find_by_id(class_id) if class_id else None
    if school_class is None or school_class.teacher_id != teacher_id:
        errors.append("Choose one of your classes.")

    raw_due = form.get("due_at")
    due_at, due_error = parse_datetime(raw_due, "due_at")
    if due_error:
        errors.append(due_error)
    elif due_at is None:
        errors.append("Due date is required.")

    question_ids = _question_ids(form)
    if question_ids is None:
        errors.append("Choose valid questions.")
        question_ids = []
    elif not question_ids:
        errors.append("Choose at least one question.")
    else:
        for question_id in question_ids:
            question = Question.find_by_id(question_id)
            if question is None or question.exam_id is not None:
                errors.append("Choose questions from the practice question bank.")
                break

    values["class_id"] = class_id
    values["due_at"] = due_at
    values["question_ids"] = question_ids
    return values, errors

"""Teacher homework read models and form validation (US-31, US-58)."""
from app.controllers.api.helpers import parse_datetime
from app.database import get_db
from app.models.homework_assignment import HomeworkAssignment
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


def teacher_homework_rows(teacher_id):
    """Homework cards for one teacher, including class details and question count."""
    rows = []
    for homework in HomeworkAssignment.list_for_teacher(teacher_id):
        school_class = SchoolClass.find_by_id(homework.class_id)
        rows.append({
            "id": homework.id,
            "title": homework.title,
            "due_at": homework.due_at,
            "created_at": homework.created_at,
            "class_name": school_class.name if school_class is not None else "Unknown class",
            "class_section": school_class.section if school_class is not None else "",
            "question_count": len(homework.question_ids()),
        })
    return rows


def build_attempt_matrix(homework):
    """Class students x homework questions, with attempt status scoped to this homework."""
    school_class = SchoolClass.find_by_id(homework.class_id)
    students = school_class.students() if school_class is not None else []
    questions = homework.questions()
    attempted = set()
    if students and questions:
        question_ids = [question.id for question in questions]
        placeholders = ", ".join(["%s"] * len(question_ids))
        rows = get_db().fetch_all(
            f"""
            SELECT DISTINCT pa.student_id, pa.question_id
            FROM practice_attempts pa
            JOIN class_students cs
              ON cs.student_id = pa.student_id AND cs.class_id = %s
            WHERE pa.homework_id = %s
              AND pa.question_id IN ({placeholders})
            """, (homework.class_id, homework.id, *question_ids))
        attempted = {(row["student_id"], row["question_id"]) for row in rows}

    cell_rows = []
    for student in students:
        cells = [{
            "question_id": question.id,
            "attempted": (student["id"], question.id) in attempted,
        } for question in questions]
        cell_rows.append({
            "student_id": student["id"],
            "name": student["name"],
            "email": student["email"],
            "cells": cells,
        })
    return {
        "students": cell_rows,
        "questions": questions,
        "attempted_count": len(attempted),
        "total_cells": len(students) * len(questions),
    }

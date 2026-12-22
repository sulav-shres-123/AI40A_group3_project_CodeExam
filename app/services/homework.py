"""Read models for the teacher homework pages (US-31)."""
from app.database import get_db
from app.models.homework_assignment import HomeworkAssignment
from app.models.school_class import SchoolClass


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

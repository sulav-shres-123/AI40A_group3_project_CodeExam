"""Read models for the teacher homework pages (US-31)."""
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

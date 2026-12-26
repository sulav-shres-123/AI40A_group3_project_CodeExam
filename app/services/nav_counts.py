"""Read-only figures for the sidebar: the badges beside the links, and where two links point.

Students: how many exams are open to them right now ("1 open").
Teachers: how many of their exams are live ("5 live"), how many practice questions wait for
their review, the exam the Live monitor link opens, and the class whose discussion opens.
Admins: how many users and classes there are, and an exam for the Live monitor link.

Nothing here writes to the database. A badge must never break a page, so a failed query
leaves the badges out instead of raising.
"""
from app.services import clock


def nav_counts(user):
    if user is None:
        return {}
    try:
        if user.role == "student":
            return _student(user)
        if user.role == "teacher":
            return _teacher(user)
        if user.role == "admin":
            return _admin()
    except Exception:          # noqa: BLE001 - a missing badge is better than a broken page
        return {}
    return {}


def _student(user):
    from app.models.exam import Exam
    from app.models.exam_session import ExamSession
    from app.services.sessions import exam_state

    now = clock.now()
    open_count = 0
    for exam in Exam.list_published_for_student(user.id):
        state = exam_state(exam, ExamSession.find_for(exam.id, user.id), now)
        if state in ("open", "in_progress"):
            open_count += 1
    return {"open_exams": open_count}


def _live_exams(teacher_id=None):
    """Published exams whose window contains now, soonest to close first."""
    from app.models.exam import Exam

    now = clock.now()
    where = ["status = 'published'", "(opens_at IS NULL OR opens_at <= %s)",
             "(closes_at IS NULL OR closes_at > %s)"]
    params = [now, now]
    if teacher_id is not None:
        where.append("teacher_id = %s")
        params.append(teacher_id)
    return Exam.db().fetch_all(
        f"SELECT id FROM exams WHERE {' AND '.join(where)} "
        "ORDER BY closes_at IS NULL, closes_at, id", tuple(params))


def _monitor_exam_id(live, teacher_id=None):
    """The exam the Live monitor link opens: a live one, or else the last one that ran.

    Without the second choice the link has nowhere to go between exams. An exam that has
    not opened yet is only picked when nothing has run.
    """
    from app.models.exam import Exam

    if live:
        return live[0]["id"]
    owner = "" if teacher_id is None else "AND teacher_id = %s "
    params = (() if teacher_id is None else (teacher_id,)) + (clock.now(),)
    latest = Exam.db().fetch_one(
        f"SELECT id FROM exams WHERE status IN ('published', 'closed') {owner}"
        "ORDER BY COALESCE(opens_at > %s, 0), opens_at IS NULL, opens_at DESC, id DESC "
        "LIMIT 1", params)
    return latest["id"] if latest else None


def _teacher(user):
    from app.models.question import Question
    from app.models.school_class import SchoolClass

    live = _live_exams(user.id)
    classes = SchoolClass.list_for_teacher(user.id)
    return {
        "live_exams": len(live),
        "monitor_exam_id": _monitor_exam_id(live, user.id),
        "pending_reviews": len(Question.list_pending_for_teacher(user.id)),
        "first_class_id": classes[0].id if classes else None,
    }


def _admin():
    from app.models.school_class import SchoolClass
    from app.models.user import User

    live = _live_exams()
    return {
        "users": len(User.list_all()),
        "classes": len(SchoolClass.list_all()),
        "live_exams": len(live),
        "monitor_exam_id": _monitor_exam_id(live),
    }

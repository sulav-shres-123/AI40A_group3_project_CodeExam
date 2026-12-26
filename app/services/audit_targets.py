"""Readable names for audit log targets: "Bina Thapa" instead of "User 23" (US-29).

One query per kind of target, never one per row. A target that was deleted since keeps a
plain "Class 4 (deleted)" label so the entry still makes sense.
"""
from app.database import get_db

KINDS = {
    "user": "User", "class": "Class", "exam": "Exam", "homework": "Homework",
    "question": "Question", "session": "Exam attempt", "submission": "Answer",
}


def _fetch(sql, ids):
    marks = ", ".join(["%s"] * len(ids))
    return get_db().fetch_all(sql.format(marks=marks), tuple(ids))


def _labels_for(kind, ids):
    if kind == "user":
        rows = _fetch("SELECT id, name AS label FROM users WHERE id IN ({marks})", ids)
    elif kind == "class":
        rows = _fetch("SELECT id, CONCAT(name, ' ', section) AS label FROM classes"
                      " WHERE id IN ({marks})", ids)
    elif kind == "exam":
        rows = _fetch("SELECT id, title AS label FROM exams WHERE id IN ({marks})", ids)
    elif kind == "homework":
        rows = _fetch("SELECT id, title AS label FROM homework_assignments"
                      " WHERE id IN ({marks})", ids)
    elif kind == "question":
        rows = _fetch("SELECT id, title AS label FROM questions WHERE id IN ({marks})", ids)
    elif kind == "session":
        rows = _fetch("SELECT s.id, CONCAT(u.name, ', ', e.title) AS label"
                      " FROM exam_sessions s JOIN users u ON u.id = s.student_id"
                      " JOIN exams e ON e.id = s.exam_id WHERE s.id IN ({marks})", ids)
    elif kind == "submission":
        rows = _fetch("SELECT sub.id, CONCAT(u.name, ', ', e.title, ' Q', q.position) AS label"
                      " FROM submissions sub JOIN exam_sessions s ON s.id = sub.session_id"
                      " JOIN users u ON u.id = s.student_id JOIN exams e ON e.id = s.exam_id"
                      " JOIN questions q ON q.id = sub.question_id"
                      " WHERE sub.id IN ({marks})", ids)
    else:
        return {}
    return {row["id"]: row["label"] for row in rows}


def target_labels(entries):
    """{(target_type, target_id): "readable name"} for audit entries."""
    wanted = {}
    for entry in entries:
        if entry.target_type and entry.target_id is not None:
            wanted.setdefault(entry.target_type, set()).add(entry.target_id)
    labels = {}
    for kind, ids in wanted.items():
        found = _labels_for(kind, sorted(ids))
        noun = KINDS.get(kind, kind.replace("_", " ").capitalize())
        for target_id in ids:
            name = found.get(target_id)
            labels[(kind, target_id)] = name if name else f"{noun} {target_id} (deleted)"
    return labels

"""Read-only figures for the dashboards: homework progress, the latest result and the latest
practice attempt for a student; how many students started and submitted each exam for a teacher.

Nothing here writes to the database. Times are returned as naive UTC datetimes; the callers
turn them into ISO strings (BaseModel.iso) for the browser.
"""
from app.database import get_db


def homework_progress(student_id, now):
    """The student's homework, soonest due first: questions done (fully passed) out of all."""
    from app.models.homework_assignment import HomeworkAssignment

    assigned = HomeworkAssignment.list_for_student(student_id)
    labels = class_labels([homework.class_id for homework in assigned])
    items = []
    for homework in assigned:
        question_ids = homework.question_ids()
        done = 0
        if question_ids:
            marks = ", ".join(["%s"] * len(question_ids))
            row = get_db().fetch_one(
                f"""SELECT COUNT(DISTINCT question_id) AS n FROM practice_attempts
                    WHERE homework_id = %s AND student_id = %s AND question_id IN ({marks})
                      AND status = 'completed' AND tests_total > 0
                      AND tests_passed = tests_total""",
                (homework.id, student_id, *question_ids))
            done = int(row["n"]) if row else 0
        # started: any attempt or saved draft, so the button says Start or Continue (#41)
        started = done > 0 or get_db().fetch_one(
            """SELECT 1 AS x FROM practice_attempts WHERE homework_id = %s AND student_id = %s
               UNION ALL
               SELECT 1 FROM homework_snapshots WHERE homework_id = %s AND student_id = %s
               LIMIT 1""", (homework.id, student_id, homework.id, student_id)) is not None
        items.append({
            "id": homework.id,
            "title": homework.title,
            "class_name": labels.get(homework.class_id, ""),
            "due_at": homework.due_at,
            "is_late": homework.is_late(now),
            "question_count": len(question_ids),
            "done_count": done,
            "started": started,
        })
    items.sort(key=lambda item: (item["due_at"] is None, item["due_at"] or now))
    return items


def class_labels(class_ids):
    """{class_id: "Name Section"} for the given classes."""
    ids = sorted({class_id for class_id in class_ids if class_id is not None})
    if not ids:
        return {}
    marks = ", ".join(["%s"] * len(ids))
    rows = get_db().fetch_all(
        f"SELECT id, name, section FROM classes WHERE id IN ({marks})", tuple(ids))
    return {row["id"]: f"{row['name']} {row['section']}".strip() for row in rows}


def best_practice_attempts(student_id):
    """{question_id: {"passed", "total"}}: the student's best graded attempt at each question."""
    rows = get_db().fetch_all(
        """SELECT question_id, tests_passed, tests_total FROM practice_attempts
           WHERE student_id = %s AND status = 'completed' AND tests_total > 0
             AND homework_id IS NULL""",
        (student_id,))
    best = {}
    for row in rows:
        passed, total = int(row["tests_passed"] or 0), int(row["tests_total"])
        current = best.get(row["question_id"])
        if current is None or passed / total > current["passed"] / current["total"]:
            best[row["question_id"]] = {"passed": passed, "total": total}
    return best


def latest_exam_result(student_id):
    """The newest exam the student submitted: its score so far, the total and when it was graded.

    A teacher's override counts instead of the automatic score. While any answer is still being
    graded, "graded" is False and the score is left out (an ungraded answer is not a zero).
    """
    row = get_db().fetch_one(
        """SELECT e.id AS exam_id, e.title, MAX(s.submitted_at) AS submitted_at,
                  MAX(s.graded_at) AS graded_at,
                  SUM(COALESCE(o.manual_score, CASE WHEN s.status = 'graded' THEN s.auto_score END))
                      AS score,
                  SUM(o.manual_score IS NULL AND s.status <> 'graded') AS waiting
           FROM exam_sessions es
           JOIN exams e ON e.id = es.exam_id
           JOIN submissions s ON s.session_id = es.id AND s.is_final = 1
           LEFT JOIN grade_overrides o ON o.submission_id = s.id
           WHERE es.student_id = %s
           GROUP BY es.id, e.id, e.title
           ORDER BY submitted_at DESC
           LIMIT 1""", (student_id,))
    if row is None:
        return None
    total = get_db().fetch_one(
        "SELECT COALESCE(SUM(points), 0) AS total FROM questions WHERE exam_id = %s",
        (row["exam_id"],))
    graded = int(row["waiting"] or 0) == 0
    return {
        "exam": row["title"],
        "score": float(row["score"]) if graded and row["score"] is not None else None,
        "total": float(total["total"]) if total else 0.0,
        "graded": graded,
        "graded_at": row["graded_at"],
        "submitted_at": row["submitted_at"],
    }


def latest_practice_attempt(student_id):
    """The student's newest practice or homework attempt, with its question title."""
    row = get_db().fetch_one(
        """SELECT pa.status, pa.tests_passed, pa.tests_total, pa.attempted_at, pa.homework_id,
                  q.title
           FROM practice_attempts pa
           JOIN questions q ON q.id = pa.question_id
           WHERE pa.student_id = %s
           ORDER BY pa.attempted_at DESC, pa.id DESC
           LIMIT 1""", (student_id,))
    if row is None:
        return None
    from app.models.practice_attempt import PracticeAttempt
    return {
        "title": row["title"],
        "tests_passed": row["tests_passed"] or 0,
        "tests_total": row["tests_total"] or 0,
        "passed": PracticeAttempt.is_full_pass(row["status"], row["tests_passed"],
                                               row["tests_total"]),
        "homework": row["homework_id"] is not None,
        "attempted_at": row["attempted_at"],
    }


def exam_session_counts(exam_ids):
    """{exam_id: {"students", "started", "submitted"}} for the teacher's exam list.

    students: everyone in the exam's classes; started: has a session; submitted: the session
    is submitted or expired (auto-submitted at the deadline).
    """
    if not exam_ids:
        return {}
    marks = ", ".join(["%s"] * len(exam_ids))
    counts = {exam_id: {"students": 0, "started": 0, "submitted": 0} for exam_id in exam_ids}
    for row in get_db().fetch_all(
            f"""SELECT ec.exam_id, COUNT(DISTINCT cs.student_id) AS n
                FROM exam_classes ec JOIN class_students cs ON cs.class_id = ec.class_id
                WHERE ec.exam_id IN ({marks}) GROUP BY ec.exam_id""", tuple(exam_ids)):
        counts[row["exam_id"]]["students"] = int(row["n"])
    for row in get_db().fetch_all(
            f"""SELECT exam_id, COUNT(*) AS started,
                       SUM(status IN ('submitted', 'expired')) AS submitted
                FROM exam_sessions WHERE exam_id IN ({marks}) GROUP BY exam_id""",
            tuple(exam_ids)):
        counts[row["exam_id"]]["started"] = int(row["started"])
        counts[row["exam_id"]]["submitted"] = int(row["submitted"] or 0)
    return counts


def session_score(session_id):
    """A submitted session's score: overrides first, then graded automatic scores.
    None while any final answer is still waiting to be graded."""
    row = get_db().fetch_one(
        """SELECT SUM(COALESCE(o.manual_score, CASE WHEN s.status = 'graded' THEN s.auto_score END))
                      AS score,
                  SUM(o.manual_score IS NULL AND s.status <> 'graded') AS waiting,
                  COUNT(*) AS n
           FROM submissions s LEFT JOIN grade_overrides o ON o.submission_id = s.id
           WHERE s.session_id = %s AND s.is_final = 1""", (session_id,))
    if row is None or int(row["waiting"] or 0) > 0:
        return None
    return float(row["score"] or 0)

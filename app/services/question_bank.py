"""The teacher's question bank (#25): their questions, and the exams one can be copied into."""
from app.database import get_db


def question_bank_for(teacher_id):
    """(questions, targets): every question the teacher wrote, with a preview, and their exams
    that nobody has started yet."""
    db = get_db()
    rows = db.fetch_all(
        """SELECT q.id, q.title, q.points, q.position, q.source, q.statement,
                  e.id AS exam_id, e.title AS exam_title,
                  (SELECT COUNT(*) FROM test_cases t WHERE t.question_id = q.id) AS test_count,
                  (SELECT COUNT(*) FROM test_cases t
                    WHERE t.question_id = q.id AND t.is_hidden = 1) AS hidden_count
           FROM questions q
           LEFT JOIN exams e ON e.id = q.exam_id
           WHERE e.teacher_id = %s
              OR (q.exam_id IS NULL AND q.author_id = %s AND q.source = 'teacher')
           ORDER BY e.id IS NULL, e.title, e.id, q.position, q.title, q.id""",
        (teacher_id, teacher_id))
    samples = {}
    ids = [row["id"] for row in rows]
    if ids:
        marks = ", ".join(["%s"] * len(ids))
        for test in db.fetch_all(
                f"""SELECT question_id, stdin, expected_stdout FROM test_cases
                    WHERE is_hidden = 0 AND question_id IN ({marks})
                    ORDER BY question_id, position, id""", tuple(ids)):
            samples.setdefault(test["question_id"], []).append(test)
    targets = db.fetch_all(
        """SELECT e.id, e.title FROM exams e
           WHERE e.teacher_id = %s AND e.status IN ('draft', 'published')
             AND NOT EXISTS (SELECT 1 FROM exam_sessions s WHERE s.exam_id = e.id)
           ORDER BY e.title, e.id""",
        (teacher_id,))
    questions = []
    for row in rows:
        points = float(row["points"]) if row["points"] is not None else None
        questions.append({
            "id": row["id"],
            "title": row["title"],
            "statement": row["statement"] or "",
            "samples": samples.get(row["id"], [])[:3],
            "points_text": f"{points:g}" if points is not None else "—",
            "position": row["position"],
            "source": row["source"],
            "exam_id": row["exam_id"],
            "exam_title": row["exam_title"],
            "test_count": row["test_count"],
            "hidden_count": int(row["hidden_count"] or 0),
            "sample_count": int(row["test_count"] or 0) - int(row["hidden_count"] or 0),
        })
    return questions, targets

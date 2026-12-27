"""Exam model: one row of the exams table (US-02 create exam).

Finding, deleting and the ownership check (the teacher, or any admin) are inherited from
BaseModel. update() is overridden, because for an exam None means "clear the date".
"""
from app.models.base_model import BaseModel
from app.models.exam_session import ExamSession
from app.models.question import Question
from app.models.test_case import TestCase

STATUSES = ("draft", "published", "closed", "archived")


class Exam(BaseModel):
    TABLE = "exams"
    COLUMNS = ("id", "title", "teacher_id", "duration_minutes", "opens_at", "closes_at",
               "language", "status", "instructions", "tab_warning_after",
               "similarity_enabled")
    EDITABLE = ("title", "duration_minutes", "opens_at", "closes_at", "instructions",
                "tab_warning_after")
    OWNER_COLUMN = "teacher_id"               # is_owned_by(): the teacher, or any admin
    STATUSES = STATUSES

    def __init__(self, id, title, teacher_id, duration_minutes, opens_at, closes_at,
                 language, status, instructions=None, tab_warning_after=3,
                 similarity_enabled=0):
        self.id = id
        self.title = title
        self.teacher_id = teacher_id
        self.duration_minutes = duration_minutes
        self.opens_at = opens_at
        self.closes_at = closes_at
        self.language = language
        self.status = status
        self.instructions = instructions
        self.tab_warning_after = 3 if tab_warning_after is None else tab_warning_after
        self.similarity_enabled = bool(similarity_enabled)

    # from_row, find_by_id, delete (questions and tests go too, ON DELETE CASCADE),
    # is_owned_by: inherited from BaseModel

    @classmethod
    def create(cls, teacher_id, title, duration_minutes, language="python",
               opens_at=None, closes_at=None, status="draft", instructions=None,
               tab_warning_after=3):
        """New exams always start as a draft (US-02)."""
        if status not in STATUSES:
            raise ValueError(f"Unknown exam status: {status}")
        return cls.insert(title=title, teacher_id=teacher_id, duration_minutes=duration_minutes,
                          opens_at=opens_at, closes_at=closes_at, language=language,
                          status=status, instructions=instructions,
                          tab_warning_after=tab_warning_after)

    @classmethod
    def list_overview(cls, *, teacher_id=None, status=None):
        """Teacher/admin exam list (US-10) with classes and question totals.

        Three queries in total, never one per exam: the exams, every class of every
        exam, then the question counts and point totals in one GROUP BY.
        """
        where, params = [], []
        if status is None:
            where.append("e.status <> 'archived'")
        else:
            where.append("e.status = %s")
            params.append(status)
        if teacher_id is not None:
            where.append("e.teacher_id = %s")
            params.append(teacher_id)

        rows = cls.db().fetch_all(
            f"""
            SELECT e.id, e.title, e.status, e.opens_at, e.closes_at,
                   e.duration_minutes, u.name AS teacher_name
            FROM exams e
            JOIN users u ON u.id = e.teacher_id
            WHERE {' AND '.join(where)}
            ORDER BY e.opens_at IS NULL, e.opens_at, e.title, e.id
            """, tuple(params))
        if not rows:
            return []

        exam_ids = [row["id"] for row in rows]
        placeholders = ", ".join(["%s"] * len(exam_ids))

        classes = {exam_id: [] for exam_id in exam_ids}
        for row in cls.db().fetch_all(
                f"""
                SELECT ec.exam_id, c.id, c.name, c.section
                FROM exam_classes ec
                JOIN classes c ON c.id = ec.class_id
                WHERE ec.exam_id IN ({placeholders})
                ORDER BY c.name, c.section, c.id
                """, tuple(exam_ids)):
            classes[row["exam_id"]].append(
                {"id": row["id"], "name": row["name"], "section": row["section"]})

        totals = {exam_id: (0, 0.0) for exam_id in exam_ids}
        for row in cls.db().fetch_all(
                f"""
                SELECT exam_id, COUNT(*) AS n, COALESCE(SUM(points), 0) AS total
                FROM questions
                WHERE exam_id IN ({placeholders})
                GROUP BY exam_id
                """, tuple(exam_ids)):
            totals[row["exam_id"]] = (int(row["n"]), float(row["total"]))

        # Started exams can only be archived, so the list hides Unpublish and Delete for them.
        started = {row["exam_id"] for row in cls.db().fetch_all(
            f"SELECT DISTINCT exam_id FROM exam_sessions WHERE exam_id IN ({placeholders})",
            tuple(exam_ids))}

        overview = []
        for row in rows:
            question_count, total_points = totals[row["id"]]
            overview.append({
                "id": row["id"],
                "title": row["title"],
                "status": row["status"],
                "opens_at": cls.iso(row["opens_at"]),
                "closes_at": cls.iso(row["closes_at"]),
                "duration_minutes": row["duration_minutes"],
                "teacher_name": row["teacher_name"],
                "classes": classes[row["id"]],
                "question_count": question_count,
                "total_points": total_points,
                "has_started": row["id"] in started,
            })
        return overview

    @classmethod
    def list_with_attempts(cls, teacher_id):
        """Rows for the grading page: this teacher's exams that someone has started, with how
        many started and finished. Exams with finished attempts come first."""
        return cls.db().fetch_all(
            """SELECT e.id, e.title, e.status, e.closes_at,
                      COUNT(s.id) AS started,
                      SUM(CASE WHEN s.status <> 'active' THEN 1 ELSE 0 END) AS finished
               FROM exams e
               JOIN exam_sessions s ON s.exam_id = e.id
               WHERE e.teacher_id = %s
               GROUP BY e.id, e.title, e.status, e.closes_at
               ORDER BY finished > 0 DESC, e.closes_at DESC, e.id DESC""",
            (teacher_id,))

    @classmethod
    def list_published_for_student(cls, student_id):
        """Published exams assigned to any class the student is in (US-12), soonest first."""
        return cls.from_rows(cls.db().fetch_all(
            """
            SELECT DISTINCT e.*
            FROM exams e
            JOIN exam_classes ec ON ec.exam_id = e.id
            JOIN class_students cs ON cs.class_id = ec.class_id
            WHERE e.status = 'published' AND cs.student_id = %s
            ORDER BY e.opens_at IS NULL, e.opens_at, e.id
            """, (student_id,)))

    @classmethod
    def classes_for_student(cls, student_id):
        """{exam_id: [{id, name, section}]} for published exams assigned to the student's classes."""
        rows = cls.db().fetch_all(
            """
            SELECT DISTINCT ec.exam_id, c.id, c.name, c.section
            FROM exam_classes ec
            JOIN classes c ON c.id = ec.class_id
            JOIN class_students cs ON cs.class_id = ec.class_id
            WHERE cs.student_id = %s
            ORDER BY c.name, c.section, c.id
            """, (student_id,))
        by_exam = {}
        for row in rows:
            by_exam.setdefault(row["exam_id"], []).append({
                "id": row["id"],
                "name": row["name"],
                "section": row["section"],
            })
        return by_exam

    def question_summary(self):
        """(question_count, total_points) only: no statements or code, safe for students."""
        row = self.db().fetch_one(
            "SELECT COUNT(*) AS n, COALESCE(SUM(points), 0) AS total"
            " FROM questions WHERE exam_id = %s", (self.id,))
        return int(row["n"]), float(row["total"])

    def update(self, **fields):
        """Override: here None means "clear it" (removes the date window, US-03), so every
        EDITABLE field that was sent is saved, even None."""
        return self.save(**{name: fields[name] for name in self.EDITABLE if name in fields})

    def set_status(self, status):
        if status not in STATUSES:
            raise ValueError(f"Unknown exam status: {status}")
        return self.save(status=status)

    def set_similarity_enabled(self, enabled):
        """Turn local token similarity on/off for this exam (master switch)."""
        return self.save(similarity_enabled=int(bool(enabled)))

    def has_started(self):
        """True once any student has started this exam. After that, only archiving is allowed."""
        # A submission always belongs to a session, so checking sessions is enough.
        return ExamSession.exists_where(exam_id=self.id)

    def class_ids(self):
        """Ids of the classes this exam is assigned to."""
        rows = self.db().fetch_all(
            "SELECT class_id FROM exam_classes WHERE exam_id = %s ORDER BY class_id", (self.id,))
        return [row["class_id"] for row in rows]

    def set_classes(self, class_ids):
        """Replace this exam's assigned classes in one transaction (US-08).

        Duplicates are ignored. Returns the saved ids, sorted.
        """
        unique = sorted(set(int(class_id) for class_id in class_ids))
        db = self.db()
        with db.transaction():
            db.execute("DELETE FROM exam_classes WHERE exam_id = %s", (self.id,))
            for class_id in unique:
                db.execute(
                    "INSERT INTO exam_classes (exam_id, class_id) VALUES (%s, %s)",
                    (self.id, class_id))
        return unique

    def is_assigned_to_student(self, student_id):
        """True if the student is in at least one class assigned to this exam."""
        return self.db().fetch_one(
            """
            SELECT 1 AS found
            FROM exam_classes ec
            JOIN class_students cs ON cs.class_id = ec.class_id
            WHERE ec.exam_id = %s AND cs.student_id = %s
            LIMIT 1
            """, (self.id, student_id)) is not None

    def to_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "teacher_id": self.teacher_id,
            "duration_minutes": self.duration_minutes,
            "opens_at": self.iso(self.opens_at),
            "closes_at": self.iso(self.closes_at),
            "language": self.language,
            "status": self.status,
            "instructions": self.instructions or "",
            "tab_warning_after": self.tab_warning_after,
            "similarity_enabled": bool(self.similarity_enabled),
        }

    def publish_problems(self):
        """Human-readable reasons this exam cannot be published yet; empty when it can.

        Each rule is its own check, so the class and window rules (US-08) and the
        question rules (US-06) stay independent.
        """
        problems = []
        if not self.class_ids():
            problems.append("Assign at least one class.")
        if self.opens_at is None or self.closes_at is None:
            problems.append("Set the open and close time.")
        elif self.closes_at <= self.opens_at:
            problems.append("The close time must be after the open time.")
        questions = Question.list_for_exam(self.id)
        if not questions:
            problems.append("The exam has no questions.")
        # The team plans to require a hidden test on every question. To relax this to
        # "at least one question with a hidden test", replace the loop with one any().
        for question in questions:
            if TestCase.hidden_count(question.id) == 0:
                problems.append(f"Question {question.position} has no hidden test.")
        return problems
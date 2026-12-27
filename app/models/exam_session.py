"""ExamSession model: one row of the exam_sessions table (US-12 start exam).

One session per student per exam (unique key uq_session_per_student). started_at and
deadline_at are always set by the server, never taken from the browser.

Finding and the ownership check are inherited from BaseModel. A session belongs only to
its student: unlike exams and classes, an admin does not own it (ADMIN_OWNS_ALL = False).
"""
from app.models.base_model import BaseModel

STATUSES = ("active", "submitted", "expired")


class ExamSession(BaseModel):
    TABLE = "exam_sessions"
    COLUMNS = ("id", "exam_id", "student_id", "started_at", "deadline_at", "time_multiplier",
               "extra_minutes", "status", "submitted_at")
    OWNER_COLUMN = "student_id"
    ADMIN_OWNS_ALL = False                    # a session belongs only to its student
    STATUSES = STATUSES

    def __init__(self, id, exam_id, student_id, started_at, deadline_at, time_multiplier,
                 extra_minutes, status, submitted_at):
        self.id = id
        self.exam_id = exam_id
        self.student_id = student_id
        self.started_at = started_at
        self.deadline_at = deadline_at
        self.time_multiplier = time_multiplier
        self.extra_minutes = extra_minutes
        self.status = status
        self.submitted_at = submitted_at

    # from_row, find_by_id, is_owned_by: inherited from BaseModel

    @classmethod
    def find_for(cls, exam_id, student_id):
        """The student's session for this exam, or None if they haven't started it."""
        return cls.find_one_where(exam_id=exam_id, student_id=student_id)

    @classmethod
    def active_for_student(cls, student_id, now):
        """The student's sessions that are still active and before their deadline.

        A session left 'active' past its deadline is ignored, so it never blocks a new
        exam before the US-19 sweep closes it.
        """
        return cls.from_rows(cls.db().fetch_all(
            "SELECT * FROM exam_sessions WHERE student_id = %s AND status = 'active'"
            " AND deadline_at > %s ORDER BY deadline_at, id", (student_id, now)))

    @classmethod
    def find_active_for_student(cls, student_id, now):
        """The student's running session, if any, so /student/exam-workspace can resume it."""
        return cls.from_row(cls.db().fetch_one(
            """SELECT * FROM exam_sessions
               WHERE student_id = %s AND status = 'active' AND deadline_at > %s
               ORDER BY started_at DESC LIMIT 1""",
            (student_id, now)))

    @classmethod
    def create(cls, exam_id, student_id, started_at, deadline_at, time_multiplier=1,
               extra_minutes=0):
        """Insert a new active session. Raises pymysql IntegrityError (1062) if the student
        already has one for this exam; app/services/sessions.py handles that."""
        return cls.insert(exam_id=exam_id, student_id=student_id,
                          started_at=started_at, deadline_at=deadline_at,
                          time_multiplier=time_multiplier, extra_minutes=extra_minutes)

    @classmethod
    def list_students_for_exam(cls, exam_id):
        """Every student in the exam's classes, with their session columns (or NULLs if
        they have not started). Used by the teacher's US-09 extension panel."""
        return cls.db().fetch_all(
            """
            SELECT DISTINCT u.id AS student_id, u.name, u.email,
                            s.id AS session_id, s.started_at, s.deadline_at,
                            s.time_multiplier, s.extra_minutes, s.status
            FROM exam_classes ec
            JOIN class_students cs ON cs.class_id = ec.class_id
            JOIN users u ON u.id = cs.student_id
            LEFT JOIN exam_sessions s ON s.exam_id = ec.exam_id AND s.student_id = u.id
            WHERE ec.exam_id = %s
            ORDER BY u.name, u.id
            """, (exam_id,))

    def to_dict(self):
        return {
            "id": self.id,
            "exam_id": self.exam_id,
            "started_at": self.iso(self.started_at),
            "deadline_at": self.iso(self.deadline_at),
            "status": self.status,
        }

"""ExamAccommodation: extra time set for one student before they start an exam (US-09).

A teacher who knows a student needs more time (for example 1.5x) can set it in advance.
When the student presses Start, start_session() copies it onto the new session, so the
deadline is right from the first second. After that the session itself holds the values.
"""
from app.models.base_model import BaseModel
from app.services import clock


class ExamAccommodation(BaseModel):
    TABLE = "exam_accommodations"
    COLUMNS = ("id", "exam_id", "student_id", "time_multiplier", "extra_minutes", "updated_at")
    ADMIN_OWNS_ALL = False

    def __init__(self, id, exam_id, student_id, time_multiplier=1, extra_minutes=0,
                 updated_at=None):
        self.id = id
        self.exam_id = exam_id
        self.student_id = student_id
        self.time_multiplier = time_multiplier
        self.extra_minutes = extra_minutes
        self.updated_at = updated_at

    @classmethod
    def find_for(cls, exam_id, student_id):
        return cls.find_one_where(exam_id=exam_id, student_id=student_id)

    @classmethod
    def for_exam(cls, exam_id):
        """{student_id: ExamAccommodation} for every student with extra time set."""
        return {row.student_id: row for row in cls.find_all_where(exam_id=exam_id)}

    @classmethod
    def set_for(cls, exam_id, student_id, time_multiplier, extra_minutes):
        """Insert or replace this student's planned extra time for the exam."""
        cls._write(
            """
            INSERT INTO exam_accommodations
                (exam_id, student_id, time_multiplier, extra_minutes, updated_at)
            VALUES (%s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE time_multiplier = VALUES(time_multiplier),
                                    extra_minutes = VALUES(extra_minutes),
                                    updated_at = VALUES(updated_at)
            """, (exam_id, student_id, time_multiplier, extra_minutes, clock.now()))
        return cls.find_for(exam_id, student_id)

    def to_dict(self):
        return {
            "exam_id": self.exam_id,
            "student_id": self.student_id,
            "time_multiplier": float(self.time_multiplier),
            "extra_minutes": int(self.extra_minutes),
            "updated_at": self.iso(self.updated_at),
        }

"""Exam model: one row of the exams table (US-02 create exam)."""
from app.models.base_model import BaseModel

STATUSES = ("draft", "published", "closed", "archived")


def _iso(value):
    return value.isoformat() if value is not None else None


class Exam(BaseModel):
    STATUSES = STATUSES

    def __init__(self, id, title, teacher_id, duration_minutes, opens_at, closes_at,
                 language, status):
        self.id = id
        self.title = title
        self.teacher_id = teacher_id
        self.duration_minutes = duration_minutes
        self.opens_at = opens_at
        self.closes_at = closes_at
        self.language = language
        self.status = status

    @classmethod
    def from_row(cls, row):
        if row is None:
            return None
        return cls(row["id"], row["title"], row["teacher_id"], row["duration_minutes"],
                   row["opens_at"], row["closes_at"], row["language"], row["status"])

    @classmethod
    def find_by_id(cls, exam_id):
        return cls.from_row(cls.db().fetch_one("SELECT * FROM exams WHERE id = %s", (exam_id,)))

    @classmethod
    def create(cls, teacher_id, title, duration_minutes, language="python",
               opens_at=None, closes_at=None, status="draft"):
        """New exams always start as a draft (US-02)."""
        if status not in STATUSES:
            raise ValueError(f"Unknown exam status: {status}")
        db = cls.db()
        with db.transaction():
            new_id = db.execute(
                """
                INSERT INTO exams (title, teacher_id, duration_minutes, opens_at,
                                   closes_at, language, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (title, teacher_id, duration_minutes, opens_at, closes_at, language, status))
        return cls.find_by_id(new_id)

    def is_owned_by(self, user):
        """Teachers may only touch their own exams; admins may touch any."""
        return user is not None and (user.role == "admin" or self.teacher_id == user.id)

    def to_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "teacher_id": self.teacher_id,
            "duration_minutes": self.duration_minutes,
            "opens_at": _iso(self.opens_at),
            "closes_at": _iso(self.closes_at),
            "language": self.language,
            "status": self.status,
        }

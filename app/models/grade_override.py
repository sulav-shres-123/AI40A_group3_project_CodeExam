"""GradeOverride model: one row of grade_overrides.

A teacher's manual score for one submission. It is stored separately from
submissions.auto_score, so the automatic result stays available for review and audit.
Updating an override reuses the same row; audit_log keeps the history of changes.
"""
from app.models.base_model import BaseModel
from app.services import clock


class GradeOverride(BaseModel):
    TABLE = "grade_overrides"
    COLUMNS = ("id", "submission_id", "teacher_id", "manual_score", "comment", "created_at")
    OWNER_COLUMN = "teacher_id"

    def __init__(self, id, submission_id, teacher_id, manual_score, comment, created_at):
        self.id = id
        self.submission_id = submission_id
        self.teacher_id = teacher_id
        self.manual_score = manual_score
        self.comment = comment
        self.created_at = created_at

    @classmethod
    def find_for_submission(cls, submission_id):
        return cls.from_row(cls.db().fetch_one(
            """SELECT * FROM grade_overrides
               WHERE submission_id = %s
               ORDER BY id DESC LIMIT 1""", (submission_id,)))

    @classmethod
    def for_submissions(cls, submission_ids):
        """{submission_id: GradeOverride} for a page of submissions, one query."""
        ids = sorted(set(submission_ids))
        if not ids:
            return {}
        placeholders = ", ".join(["%s"] * len(ids))
        rows = cls.db().fetch_all(
            f"SELECT * FROM grade_overrides WHERE submission_id IN ({placeholders}) ORDER BY id",
            tuple(ids))
        return {override.submission_id: override for override in map(cls.from_row, rows)}

    @classmethod
    def save_for(cls, submission_id, teacher_id, manual_score, comment, when=None):
        """Insert or replace the single override for this submission."""
        when = clock.now() if when is None else when
        existing = cls.find_for_submission(submission_id)
        if existing is not None:
            return existing.save(teacher_id=teacher_id, manual_score=manual_score,
                                 comment=comment, created_at=when)
        return cls.insert(submission_id=submission_id, teacher_id=teacher_id,
                          manual_score=manual_score, comment=comment, created_at=when)

    def to_dict(self):
        return {
            "id": self.id,
            "submission_id": self.submission_id,
            "teacher_id": self.teacher_id,
            "manual_score": float(self.manual_score),
            "comment": self.comment,
            "created_at": self.iso(self.created_at),
        }

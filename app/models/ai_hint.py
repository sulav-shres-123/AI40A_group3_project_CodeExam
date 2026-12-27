"""AiHint: one AI hint a student received in practice or homework (US-35).

The row keeps a fingerprint of the code the hint was about (code_hash, code_lines), so the
page can say which version of the code a hint refers to, and recent rows count towards the
per-student hint limit. The timestamp always comes from the server clock.
"""
import hashlib

from app.models.base_model import BaseModel
from app.services import clock


def code_fingerprint(code):
    """(sha256 hex of the code, number of lines) for the version a hint was about."""
    text = code or ""
    return hashlib.sha256(text.encode("utf-8")).hexdigest(), len(text.splitlines())


class AiHint(BaseModel):
    TABLE = "ai_hints"
    COLUMNS = ("id", "student_id", "question_id", "homework_id", "code_hash", "code_lines",
               "hint", "created_at")
    OWNER_COLUMN = "student_id"
    ADMIN_OWNS_ALL = False
    DEFAULT_ORDER = "created_at, id"

    def __init__(self, id, student_id, question_id, homework_id, code_hash, code_lines,
                 hint, created_at):
        self.id = id
        self.student_id = student_id
        self.question_id = question_id
        self.homework_id = homework_id
        self.code_hash = code_hash
        self.code_lines = code_lines
        self.hint = hint
        self.created_at = created_at

    @classmethod
    def create(cls, student_id, question_id, code, hint, homework_id=None):
        """Record one hint; created_at is always the server's current time."""
        code_hash, code_lines = code_fingerprint(code)
        return cls.insert(student_id=student_id, question_id=question_id,
                          homework_id=homework_id, code_hash=code_hash,
                          code_lines=code_lines, hint=hint, created_at=clock.now())

    @classmethod
    def times_since(cls, student_id, since):
        """When this student received hints after `since` (not at it), oldest first."""
        rows = cls.db().fetch_all(
            "SELECT created_at FROM ai_hints WHERE student_id = %s AND created_at > %s"
            " ORDER BY created_at, id", (student_id, since))
        return [row["created_at"] for row in rows]

    def to_dict(self):
        return {
            "id": self.id,
            "question_id": self.question_id,
            "homework_id": self.homework_id,
            "hint": self.hint,
            "code_version": {
                "hash": self.code_hash[:12],
                "lines": self.code_lines,
                "asked_at": self.iso(self.created_at),
            },
        }

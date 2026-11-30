"""AuditLog model: the audit_log table (US-29).

Append-only: this class can add rows and read them, and nothing else. There is
deliberately no update or delete method. Only admins can read the log.
"""
import json

from app.models.base_model import BaseModel


def _iso(value):
    return value.isoformat() if value is not None else None


class AuditLog(BaseModel):
    def __init__(self, id, actor_id, action, target_type, target_id, details, created_at):
        self.id = id
        self.actor_id = actor_id
        self.action = action
        self.target_type = target_type
        self.target_id = target_id
        self.details = details
        self.created_at = created_at

    @classmethod
    def from_row(cls, row):
        if row is None:
            return None
        details = row["details"]
        if isinstance(details, (str, bytes)):
            details = json.loads(details)
        return cls(row["id"], row["actor_id"], row["action"], row["target_type"],
                   row["target_id"], details, row["created_at"])

    @classmethod
    def write(cls, actor_id, action, target_type, target_id, details=None):
        """Add one row. Call it inside the same transaction() as the change it records."""
        db = cls.db()
        with db.transaction():
            return db.execute(
                """
                INSERT INTO audit_log (actor_id, action, target_type, target_id, details)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (actor_id, action, target_type, target_id,
                 json.dumps(details) if details is not None else None))

    @classmethod
    def list_recent(cls, limit=50):
        rows = cls.db().fetch_all(
            "SELECT * FROM audit_log ORDER BY id DESC LIMIT %s", (int(limit),))
        return [cls.from_row(row) for row in rows]

    def to_dict(self):
        return {
            "id": self.id,
            "actor_id": self.actor_id,
            "action": self.action,
            "target_type": self.target_type,
            "target_id": self.target_id,
            "details": self.details,
            "created_at": _iso(self.created_at),
        }

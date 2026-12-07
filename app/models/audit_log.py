"""AuditLog model: the audit_log table (US-29).

Append-only: rows can be added and read, and nothing else. save() and delete(), which
every other model inherits from BaseModel, are overridden here to refuse. Only admins
can read the log.
"""
import json

from app.models.base_model import BaseModel


class AuditLog(BaseModel):
    TABLE = "audit_log"
    COLUMNS = ("id", "actor_id", "action", "target_type", "target_id", "details", "created_at")
    DEFAULT_ORDER = "id DESC"                 # newest first

    def __init__(self, id, actor_id, action, target_type, target_id, details, created_at):
        self.id = id
        self.actor_id = actor_id
        self.action = action
        self.target_type = target_type
        self.target_id = target_id
        self.details = details
        self.created_at = created_at

    @classmethod
    def _build(cls, row):
        """Override: details is stored as JSON text, so decode it, then let the parent build."""
        details = row["details"]
        if isinstance(details, (str, bytes)):
            row = dict(row, details=json.loads(details))
        return super()._build(row)

    @classmethod
    def write(cls, actor_id, action, target_type, target_id, details=None):
        """Add one row. Call it inside the same transaction() as the change it records."""
        return cls._write(
            "INSERT INTO audit_log (actor_id, action, target_type, target_id, details)"
            " VALUES (%s, %s, %s, %s, %s)",
            (actor_id, action, target_type, target_id,
             json.dumps(details) if details is not None else None))

    @classmethod
    def list_recent(cls, limit=50):
        return cls.find_all_where(limit=limit)

    # ---- overrides: the audit log is append-only, so changing or deleting is refused ----
    def save(self, **changes):
        raise PermissionError("The audit log is append-only.")

    @classmethod
    def delete(cls, record_id):
        raise PermissionError("The audit log is append-only.")

    def to_dict(self):
        return {
            "id": self.id,
            "actor_id": self.actor_id,
            "action": self.action,
            "target_type": self.target_type,
            "target_id": self.target_id,
            "details": self.details,
            "created_at": self.iso(self.created_at),
        }

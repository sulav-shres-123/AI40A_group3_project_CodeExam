"""IntegrityEvent: one exam-time signal for the live monitoring dashboard (US-27).

Append-only and timestamped by the server clock. Events are signals that a student may
need attention, not proof of cheating.
"""
from app.models.base_model import BaseModel
from app.services import clock

EVENT_TYPES = ("tab_blur", "fullscreen_exit", "paste_attempt", "reconnect")


class IntegrityEvent(BaseModel):
    TABLE = "integrity_events"
    COLUMNS = ("id", "session_id", "event_type", "occurred_at", "detail")
    ADMIN_OWNS_ALL = False
    DEFAULT_ORDER = "occurred_at, id"
    EVENT_TYPES = EVENT_TYPES

    def __init__(self, id, session_id, event_type, occurred_at, detail=None):
        self.id = id
        self.session_id = session_id
        self.event_type = event_type
        self.occurred_at = occurred_at
        self.detail = detail

    @classmethod
    def create(cls, session_id, event_type, detail=None):
        if event_type not in EVENT_TYPES:
            raise ValueError(f"Unknown integrity event type: {event_type}")
        return cls.insert(session_id=session_id, event_type=event_type,
                          occurred_at=clock.now(), detail=detail)

    @classmethod
    def counts_for_exam(cls, exam_id):
        """{session_id: {event_type: count}} for every event in this exam (US-27)."""
        rows = cls.db().fetch_all(
            """
            SELECT ie.session_id, ie.event_type, COUNT(*) AS n
            FROM integrity_events ie
            JOIN exam_sessions es ON es.id = ie.session_id
            WHERE es.exam_id = %s
            GROUP BY ie.session_id, ie.event_type
            ORDER BY ie.session_id, ie.event_type
            """, (exam_id,))
        counts = {}
        for row in rows:
            counts.setdefault(row["session_id"], {})[row["event_type"]] = int(row["n"])
        return counts

    @classmethod
    def recent_for_exam(cls, exam_id, limit=20):
        """The newest events in this exam with the student's name, newest first (read-only)."""
        return cls.db().fetch_all(
            """
            SELECT ie.id, ie.event_type, ie.occurred_at, u.name AS student_name
            FROM integrity_events ie
            JOIN exam_sessions es ON es.id = ie.session_id
            JOIN users u ON u.id = es.student_id
            WHERE es.exam_id = %s
            ORDER BY ie.occurred_at DESC, ie.id DESC
            LIMIT %s
            """, (exam_id, int(limit)))

    def to_dict(self):
        return {
            "id": self.id,
            "session_id": self.session_id,
            "event_type": self.event_type,
            "occurred_at": self.iso(self.occurred_at),
            "detail": self.detail,
        }

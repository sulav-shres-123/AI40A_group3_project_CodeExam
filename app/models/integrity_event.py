"""IntegrityEvent: one workspace integrity signal for an exam session (US-17).

Append-only: each signal inserts a new row and nothing is ever updated. occurred_at
always comes from the server clock, never from the browser.
"""
from app.models.base_model import BaseModel
from app.services import clock

MAX_DETAIL_LENGTH = 255


class IntegrityEvent(BaseModel):
    TABLE = "integrity_events"
    COLUMNS = ("id", "session_id", "event_type", "occurred_at", "detail")
    ADMIN_OWNS_ALL = False
    DEFAULT_ORDER = "id"
    EVENT_TYPES = ("tab_blur", "fullscreen_exit", "paste_attempt", "reconnect")

    def __init__(self, id, session_id, event_type, occurred_at, detail=None):
        self.id = id
        self.session_id = session_id
        self.event_type = event_type
        self.occurred_at = occurred_at
        self.detail = detail

    # from_row, find_by_id: inherited from BaseModel

    @classmethod
    def create(cls, session_id, event_type, detail=None):
        """Insert a new event stamped with the server clock and return it."""
        if event_type not in cls.EVENT_TYPES:
            raise ValueError(f"Unknown integrity event type: {event_type!r}")
        if detail is not None:
            if not isinstance(detail, str):
                raise ValueError("detail must be text.")
            if len(detail) > MAX_DETAIL_LENGTH:
                raise ValueError(
                    f"detail must be at most {MAX_DETAIL_LENGTH} characters.")
        return cls.insert(session_id=session_id, event_type=event_type,
                          occurred_at=clock.now(), detail=detail)

    @classmethod
    def list_for_session(cls, session_id):
        """Every event for this session, oldest first."""
        return cls.from_rows(cls.db().fetch_all(
            "SELECT * FROM integrity_events WHERE session_id = %s ORDER BY id",
            (session_id,)))

    def to_dict(self):
        return {
            "id": self.id,
            "session_id": self.session_id,
            "event_type": self.event_type,
            "occurred_at": self.iso(self.occurred_at),
            "detail": self.detail,
        }

"""The one place the server asks "what time is it?".

All server-side time checks (exam open/close, session start and deadline, auto-submit,
rejecting saves after the deadline) MUST use clock.now(), never datetime.now() or a time
sent by the browser. Tests change the time with:

    monkeypatch.setattr("app.services.clock.now", lambda: datetime(2026, 12, 10, 9, 0))

Call it as clock.now() (after "from app.services import clock"), not "from ... import now",
or the monkeypatch won't reach your code.
"""
from datetime import datetime, timezone


def now():
    """Current UTC time as a naive datetime, the same way DATETIME columns are stored."""
    return datetime.now(timezone.utc).replace(tzinfo=None)

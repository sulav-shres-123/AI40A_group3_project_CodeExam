"""JSON endpoint for workspace integrity events (US-17).

A student logs tab blur, fullscreen exit, paste attempts and reconnects for their own
session. Logging is best effort: unlike the exam APIs this does NOT require an active,
unexpired session, so a reconnect can still be reported after the deadline or after the
exam was submitted. The server stamps occurred_at.
"""
from app.controllers.base_controller import BaseController
from app.models.exam_session import ExamSession
from app.models.integrity_event import IntegrityEvent, MAX_DETAIL_LENGTH


class IntegrityApiController(BaseController):
    def record(self, session_id):
        """Store one integrity event for this student's session and answer 201 {}."""
        session, failure = self.find_owned(
            ExamSession, session_id, "Session not found.",
            "That session belongs to another student.")
        if failure:
            return failure

        body, failure = self.json_body()
        if failure:
            return failure

        event_type = body.get("type")
        if event_type not in IntegrityEvent.EVENT_TYPES:
            message = "type must be one of: " + ", ".join(IntegrityEvent.EVENT_TYPES) + "."
            return self.error(message, fields={"type": message})

        detail = body.get("detail")
        if detail is not None:
            if not isinstance(detail, str):
                message = "detail must be text."
                return self.error(message, fields={"detail": message})
            if len(detail) > MAX_DETAIL_LENGTH:
                message = f"detail must be at most {MAX_DETAIL_LENGTH} characters."
                return self.error(message, fields={"detail": message})

        IntegrityEvent.create(session.id, event_type, detail)
        return self.created({})

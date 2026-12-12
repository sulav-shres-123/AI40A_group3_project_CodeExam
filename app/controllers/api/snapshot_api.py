"""JSON endpoints for saved code (US-19): autosave during the exam, restore after a reload.

Saving stops at the deadline, but reading does not: a student may still open their last saved
code after time is up, when the expiry sweep turns it into a submission.
"""
from flask import request

from app.controllers.base_controller import BaseController
from app.models.code_snapshot import CodeSnapshot
from app.models.exam_session import ExamSession
from app.models.question import Question
from app.services import clock
from app.services.sessions import seconds_left

MAX_CODE_CHARS = 20000


class SnapshotApiController(BaseController):
    def save(self, session_id, question_id):
        """Store one snapshot of the current code. 201 with the server time and time left."""
        session, failure = self.active_session(session_id)
        if failure:
            return failure

        question = Question.find_by_id(question_id)
        if question is None or question.exam_id != session.exam_id:
            return self.error("Question not found.", status=404)

        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            payload = {}
        code = payload.get("code")
        if not isinstance(code, str) or not code.strip():
            return self.error("code is required.", fields={"code": "code is required."})
        if len(code) > MAX_CODE_CHARS:
            message = f"code must be at most {MAX_CODE_CHARS} characters."
            return self.error(message, fields={"code": message})

        snapshot = CodeSnapshot.create(session.id, question.id, code)
        return self.created({
            "saved_at": snapshot.iso(snapshot.saved_at),
            "seconds_remaining": seconds_left(session, clock.now()),
        })

    def get(self, session_id, question_id):
        """The newest saved code. Deliberately not active-only: readable after the deadline."""
        session = ExamSession.find_by_id(session_id)
        if session is None:
            return self.error("Session not found.", status=404)
        if session.student_id != self.current_user.id:
            return self.error("This isn't your session.", status=403)

        question = Question.find_by_id(question_id)
        if question is None or question.exam_id != session.exam_id:
            return self.error("Question not found.", status=404)

        snapshot = CodeSnapshot.latest_for(session.id, question.id)
        if snapshot is None:
            return self.error("No saved code yet.", status=404)
        return self.ok(snapshot.to_dict())

"""JSON endpoints for saving answers (US-18): one question or the whole exam. Students only."""
from flask import request

from app.controllers.base_controller import BaseController
from app.services.submissions import SubmissionError, submit_answers, submit_exam


class SessionSubmissionApiController(BaseController):
    def save_answer(self, session_id):
        """Save one question's latest code; the session stays active."""
        session, failure = self.active_session(session_id)
        if failure:
            return failure

        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return self.error("Send a JSON object with question_id and code.")
        answer = {"question_id": body.get("question_id"), "code": body.get("code")}
        try:
            saved = submit_answers(session, [answer])
        except SubmissionError as invalid:
            return self.error(invalid.message, status=invalid.status)

        submission = saved[0]
        return self.ok({
            "session_id": session.id,
            "question_id": submission.question_id,
            "submission_id": submission.id,
            "status": submission.status,
            "submitted_at": submission.submitted_at.isoformat(),
        })

    def submit(self, session_id):
        """Save the latest code for every answer and mark the session submitted."""
        session, failure = self.active_session(session_id)
        if failure:
            return failure

        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return self.error("Send a JSON object with an answers list.")
        try:
            saved, submitted_at = submit_exam(session, body.get("answers", []))
        except SubmissionError as invalid:
            return self.error(invalid.message, status=invalid.status)

        return self.ok({
            "session_id": session.id,
            "status": "submitted",
            "submitted_at": submitted_at.isoformat(),
            "submitted_questions": [submission.question_id for submission in saved],
            "submissions": [
                {"question_id": submission.question_id, "submission_id": submission.id,
                 "status": submission.status}
                for submission in saved
            ],
        })

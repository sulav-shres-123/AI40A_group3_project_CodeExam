"""JSON endpoints for the exam sidebar (US-13 backend): the questions in my session, and one
question's content.

Every endpoint starts with self.active_session() (from BaseController): own, active session,
before the deadline. Only Question.to_student_dict() is ever returned here, never the teacher
to_dict(), so hidden tests never reach the student; only their count does.
"""
from app.controllers.base_controller import BaseController
from app.models.code_snapshot import CodeSnapshot
from app.models.question import Question
from app.services import clock
from app.services.sessions import question_status

MAX_CODE_LENGTH = 100_000   # a solution longer than this is a mistake, not a solution

class SessionQuestionApiController(BaseController):
    def list_questions(self, session_id):
        """[{id, number, title, points, status}] in position order, number = 1..N."""
        session, failure = self.active_session(session_id)
        if failure:
            return failure
        return self.ok([
            {
                "id": question.id,
                "number": number,
                "title": question.title,
                "points": float(question.points),
                "status": question_status(session, question),
            }
            for number, question in enumerate(Question.list_for_exam(session.exam_id), start=1)
        ])

    def get_question(self, session_id, question_id):
        """One question, student view only (statement, starter code, sample tests and the
        number of hidden tests), plus the student's latest auto-saved code (US-16)."""
        session, failure = self.active_session(session_id)
        if failure:
            return failure
        question = Question.find_by_id(question_id)
        if question is None or question.exam_id != session.exam_id:
            return self.error("Question not found.", status=404)
        body = question.to_student_dict()
        # A submitted answer is the code the student last committed, so reload it instead of
        # an older draft snapshot (US-18 + US-16).
        from app.models.submission import Submission

        submission = Submission.find_final_for(session.id, question.id)
        if submission is not None:
            body["saved_code"] = submission.code
            body["saved_at"] = Submission.iso(submission.submitted_at)
            body["submission"] = submission.to_progress_dict()
            return self.ok(body)

        latest = CodeSnapshot.latest_for(session.id, question.id)
        body["saved_code"] = latest.code if latest else None
        body["saved_at"] = latest.iso(latest.saved_at) if latest else None
        return self.ok(body)

    def save_code(self, session_id, question_id):
        """Auto-save the student's code as a new snapshot (US-16).

        The server clock decides: a save arriving at or after the deadline is refused by
        self.active_session() with 409 and nothing is written.
        """
        session, failure = self.active_session(session_id)
        if failure:
            return failure
        question = Question.find_by_id(question_id)
        if question is None or question.exam_id != session.exam_id:
            return self.error("Question not found.", status=404)

        data, failure = self.json_body()
        if failure:
            return failure
        code = data.get("code")
        if not isinstance(code, str) or not code.strip():
            return self.invalid({"code": "Write some code before saving."})
        if len(code) > MAX_CODE_LENGTH:
            return self.invalid({"code": "This code is too long to save."})

        snapshot = CodeSnapshot.create(session.id, question.id, code, clock.now())
        return self.created(snapshot.to_dict())


"""POST /api/ai/hint: an AI hint for a practice or homework question (US-35).

Rules, in the order they are checked:
- students only (the route), and never while the student has an active exam (403);
- the question must be one the student may open: a practice-bank question, or a question
  of homework assigned to one of their classes (404 / 403 otherwise), so exam questions
  can't be asked about;
- each student gets AI_HINT_LIMIT hints in any AI_HINT_WINDOW_MINUTES minutes (429);
- if OpenRouter can't answer, the student gets a friendly 503 and the try isn't counted.
"""
import math
from datetime import timedelta

from flask import current_app

from app.controllers.api.helpers import parse_number
from app.controllers.base_controller import BaseController
from app.models.ai_hint import AiHint
from app.models.exam_session import ExamSession
from app.models.homework_assignment import HomeworkAssignment
from app.models.question import Question
from app.services import ai_hint, clock

EXAM_BLOCKED = "The hint assistant is not available during an exam."
NOT_FOUND = "Question not found."
MAX_CODE = 20000
MAX_RUN_OUTPUT = 4000       # only the end of a longer run output is sent
MAX_MESSAGE = 500


def _with_retry_after(result, seconds):
    """Add a Retry-After header to an error result, which is (response, status)."""
    response, status = result
    if seconds:
        response.headers["Retry-After"] = str(seconds)
    return response, status


class AiHintApiController(BaseController):
    def hint(self):
        data, failure = self.json_body()
        if failure:
            return failure
        if data.get("ai_transfer_consent") is not True:
            return self.error("Consent is required before code is sent to the outside AI service.",
                              status=400)
        student_id = self.current_user.id
        if ExamSession.active_for_student(student_id, clock.now()):
            return self.error(EXAM_BLOCKED, status=403)

        values, errors = self._read(data)
        if errors:
            return self.invalid(errors)
        question, failure = self._question_for_student(
            values["question_id"], values["homework_id"], student_id)
        if failure:
            return failure

        limit = current_app.config["AI_HINT_LIMIT"]
        used, wait = self._hints_used(student_id, limit)
        if wait:
            minutes = math.ceil(wait / 60)
            message = (f"You have used all {limit} hints for now. "
                       f"Try again in {minutes} minute{'s' if minutes != 1 else ''}.")
            return _with_retry_after(self.error(message, status=429), wait)

        messages = ai_hint.build_messages(question.to_student_dict(), values["code"],
                                          values["run_output"], values["message"])
        try:
            hint = ai_hint.request_hint(messages)
        except ai_hint.HintUnavailable as problem:
            return _with_retry_after(self.error(problem.message, status=503),
                                     problem.retry_after)

        with self.transaction():
            record = AiHint.create(student_id, question.id, values["code"], hint,
                                   homework_id=values["homework_id"])
        body = record.to_dict()
        body["hints_left"] = max(0, limit - used - 1)
        return self.ok(body)

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _read(data):
        values, errors = {}, {}
        values["question_id"], message = parse_number(
            data.get("question_id"), "question_id", integer=True, minimum=1)
        if message:
            errors["question_id"] = message

        values["homework_id"] = None
        if data.get("homework_id") is not None:
            values["homework_id"], message = parse_number(
                data["homework_id"], "homework_id", integer=True, minimum=1)
            if message:
                errors["homework_id"] = message

        code = data.get("code", "")
        if not isinstance(code, str):
            errors["code"] = "Must be text."
        elif len(code) > MAX_CODE:
            errors["code"] = f"Code must be {MAX_CODE} characters or fewer."
        values["code"] = code if isinstance(code, str) else ""

        run_output = data.get("run_output") or ""
        if not isinstance(run_output, str):
            errors["run_output"] = "Must be text."
            run_output = ""
        values["run_output"] = run_output[-MAX_RUN_OUTPUT:]

        student_message = data.get("message") or ""
        if not isinstance(student_message, str):
            errors["message"] = "Must be text."
        elif len(student_message.strip()) > MAX_MESSAGE:
            errors["message"] = f"Your question must be {MAX_MESSAGE} characters or fewer."
        values["message"] = student_message.strip() if isinstance(student_message, str) else ""
        return values, errors

    def _question_for_student(self, question_id, homework_id, student_id):
        """The question if this student may ask about it: (question, None) or (None, error)."""
        if homework_id is None:
            question = Question.find_practice_for_student(question_id, student_id)
            return (question, None) if question else (None, self.error(NOT_FOUND, status=404))
        homework = HomeworkAssignment.find_by_id(homework_id)
        if homework is None:
            return None, self.error("Homework not found.", status=404)
        if not homework.is_assigned_to_student(student_id):
            return None, self.error(
                "This homework isn't assigned to any of your classes.", status=403)
        if question_id not in homework.question_ids():
            return None, self.error(NOT_FOUND, status=404)
        return Question.find_by_id(question_id), None

    @staticmethod
    def _hints_used(student_id, limit):
        """(hints used in the current window, seconds to wait or 0 when one is allowed)."""
        window = timedelta(minutes=current_app.config["AI_HINT_WINDOW_MINUTES"])
        now = clock.now()
        times = AiHint.times_since(student_id, now - window)
        if len(times) < limit:
            return len(times), 0
        # Allowed again once enough of the oldest hints leave the window.
        frees_up = times[len(times) - limit] + window
        return len(times), max(1, math.ceil((frees_up - now).total_seconds()))

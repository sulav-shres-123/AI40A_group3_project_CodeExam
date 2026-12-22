"""JSON endpoints for student homework work and late-aware attempts (US-59)."""
from app.controllers.base_controller import BaseController
from app.models.homework_attempt import HomeworkAttempt
from app.models.homework_draft import HomeworkDraft
from app.models.homework_assignment import HomeworkAssignment
from app.services import clock, practice
from app.services.judge0_client import Judge0Error, Judge0Unavailable
from app.services.sandbox import ACCEPTED, INTERNAL_ERROR

MAX_CODE = 20000


class HomeworkApiController(BaseController):
    def _homework_for_student(self, homework_id):
        homework = HomeworkAssignment.find_by_id(homework_id)
        if homework is None:
            return None, self.error("Homework not found.", status=404)
        if not homework.is_assigned_to_student(self.current_user.id):
            return None, self.error("This homework isn't assigned to your class.", status=403)
        return homework, None

    @staticmethod
    def _summary(homework):
        return {
            "id": homework.id,
            "title": homework.title,
            "class_id": homework.class_id,
            "due_at": HomeworkAssignment.iso(homework.due_at),
            "is_late": homework.is_late(),
            "late": homework.is_late(),
        }

    @staticmethod
    def _question_body(homework, question, drafts, student_id):
        draft = drafts.get(question.id)
        attempt = HomeworkAttempt.latest_for(homework.id, student_id, question.id)
        body = question.to_student_dict()
        body.update({
            "saved_code": draft.code if draft is not None else None,
            "saved_at": HomeworkAssignment.iso(draft.saved_at) if draft is not None else None,
            "last_attempt": attempt.to_dict() if attempt is not None else None,
        })
        return body

    def _detail(self, homework):
        student_id = self.current_user.id
        drafts = HomeworkDraft.for_student_homework(student_id, homework.id)
        questions = [
            self._question_body(homework, question, drafts, student_id)
            for question in homework.questions()
        ]
        late = homework.is_late(clock.now())
        body = self._summary(homework)
        body.update({
            "questions": questions,
            "is_late": late,
            "late": late,
        })
        if questions:
            body["saved_code"] = questions[0].get("saved_code")
            body["saved_at"] = questions[0].get("saved_at")
        return body

    def list_homework(self):
        return self.ok({"homework": [self._summary(item)
                                     for item in HomeworkAssignment.list_for_student(
                                         self.current_user.id)]})

    def get_homework(self, homework_id):
        homework, failure = self._homework_for_student(homework_id)
        if failure:
            return failure
        return self.ok(self._detail(homework))

    def _resolve_question(self, homework, data):
        raw = data.get("question_id")
        if raw is None or raw == "":
            questions = homework.questions()
            if not questions:
                return None, self.error("This homework has no questions yet.")
            return questions[0], None
        try:
            question_id = int(raw)
        except (TypeError, ValueError):
            return None, self.invalid({"question_id": "Must be a question id."})
        question = homework.find_question(question_id)
        if question is None:
            return None, self.error("Question not found in this homework.", status=404)
        return question, None

    def save_draft(self, homework_id):
        homework, failure = self._homework_for_student(homework_id)
        if failure:
            return failure
        data, failure = self.json_body()
        if failure:
            return failure
        question, failure = self._resolve_question(homework, data)
        if failure:
            return failure
        code = data.get("code")
        if not isinstance(code, str):
            return self.invalid({"code": "Code must be text."})
        if len(code) > MAX_CODE:
            return self.invalid({"code": f"Code must be {MAX_CODE} characters or fewer."})

        draft = HomeworkDraft.save_for(homework.id, self.current_user.id, question.id, code,
                                       clock.now())
        return self.ok({
            "draft": draft.to_dict(),
            "question_id": question.id,
            "code": draft.code,
            "saved_at": HomeworkAssignment.iso(draft.saved_at),
        })

    @staticmethod
    def _result_body(position, test, result):
        body = {
            "position": position,
            "is_hidden": bool(test.is_hidden),
            "status": result.status,
        }
        if not test.is_hidden:
            body.update({
                "stdout": result.stdout,
                "stderr": result.stderr,
                "time_ms": result.time_ms,
                "memory_kb": result.memory_kb,
            })
        return body

    def create_attempt(self, homework_id):
        homework, failure = self._homework_for_student(homework_id)
        if failure:
            return failure
        data, failure = self.json_body()
        if failure:
            return failure
        question, failure = self._resolve_question(homework, data)
        if failure:
            return failure
        code = data.get("code")
        if not isinstance(code, str) or not code.strip():
            return self.invalid({"code": "Write some code first."})
        if len(code) > MAX_CODE:
            return self.invalid({"code": f"Code must be {MAX_CODE} characters or fewer."})

        now = clock.now()
        is_late = homework.is_late(now)
        HomeworkDraft.save_for(homework.id, self.current_user.id, question.id, code, now)

        try:
            tests, results = practice.grade(question, code)
        except Judge0Unavailable:
            return self.error("Could not run the code: the sandbox is not available right now.",
                              status=503)
        except Judge0Error as exc:
            return self.error(str(exc), status=502)

        if tests is None:
            return self.error("This question has no tests yet.")

        if any(result.status == INTERNAL_ERROR for result in results):
            HomeworkAttempt.create(homework.id, self.current_user.id, question.id, code,
                                   "error", None, len(tests), is_late=is_late,
                                   attempted_at=now)
            return self.error("The sandbox could not finish this attempt. Please try again.",
                              status=502)

        passed = sum(1 for result in results if result.status == ACCEPTED)
        attempt = HomeworkAttempt.create(
            homework.id, self.current_user.id, question.id, code, "completed",
            passed, len(results), is_late=is_late, attempted_at=now)
        return self.created({
            "attempt": attempt.to_dict(),
            "late": attempt.is_late,
            "results": [
                self._result_body(position, test, result)
                for position, (test, result) in enumerate(zip(tests, results), start=1)
            ],
        })

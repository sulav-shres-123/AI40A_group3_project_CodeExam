<<<<<<< HEAD
"""JSON endpoints for student homework work and late-aware attempts (US-59)."""
from app.controllers.base_controller import BaseController
from app.models.homework_attempt import HomeworkAttempt
from app.models.homework_draft import HomeworkDraft
from app.models.homework_assignment import HomeworkAssignment
=======
"""JSON endpoints for homework (US-31 teacher assignment, US-32 student completion).

Homework reuses the practice grading service and editor screen, but belongs to one class
and carries a soft due date. Late attempts are accepted and flagged late; only students in
the assigned class may read or submit it.
"""
from flask import request

from app.controllers.api.helpers import parse_datetime
from app.controllers.base_controller import BaseController
from app.models.homework_assignment import HomeworkAssignment
from app.models.homework_question import HomeworkQuestion
from app.models.homework_snapshot import HomeworkSnapshot
from app.models.practice_attempt import PracticeAttempt
from app.models.question import Question
from app.models.school_class import SchoolClass
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36
from app.services import clock, practice
from app.services.judge0_client import Judge0Error, Judge0Unavailable
from app.services.sandbox import ACCEPTED, INTERNAL_ERROR

<<<<<<< HEAD
MAX_CODE = 20000


class HomeworkApiController(BaseController):
=======
MAX_TITLE = 255
MAX_CODE = 20000
MAX_SNAPSHOT_CODE = 100_000


class HomeworkApiController(BaseController):
    # ------------------------------------------------------------------ shared helpers
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36
    def _homework_for_student(self, homework_id):
        homework = HomeworkAssignment.find_by_id(homework_id)
        if homework is None:
            return None, self.error("Homework not found.", status=404)
        if not homework.is_assigned_to_student(self.current_user.id):
<<<<<<< HEAD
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
=======
            return None, self.error(
                "This homework isn't assigned to any of your classes.", status=403)
        return homework, None

    @staticmethod
    def _question_for(homework, question_id=None):
        assignments = HomeworkQuestion.list_for_homework(homework.id)
        if not assignments:
            return None
        if question_id is None:
            chosen = assignments[0]
        else:
            chosen = next((item for item in assignments
                           if item.question_id == question_id), None)
            if chosen is None:
                return None
        return Question.find_by_id(chosen.question_id)

    @staticmethod
    def _latest_saved(homework_id, student_id, question_id):
        """Latest draft snapshot, else the code of the newest homework attempt."""
        snapshot = HomeworkSnapshot.latest_for(homework_id, student_id, question_id)
        if snapshot is not None:
            return snapshot.code, snapshot.saved_at
        attempt = PracticeAttempt.latest_for_homework(homework_id, student_id, question_id)
        if attempt is not None:
            return attempt.code, attempt.attempted_at
        return None, None

    def _question_body(self, homework, student_id, number, question):
        body = question.to_student_dict()
        body["number"] = number
        saved_code, saved_at = self._latest_saved(homework.id, student_id, question.id)
        body["saved_code"] = saved_code
        body["saved_at"] = Question.iso(saved_at)
        return body

    def _homework_body(self, homework, student_id, selected_question_id=None):
        now = clock.now()
        late = homework.is_late(now)
        questions = []
        selected = None
        for number, question in enumerate(homework.questions(), start=1):
            body = self._question_body(homework, student_id, number, question)
            questions.append(body)
            if selected is None:
                selected = body
            if selected_question_id is not None and question.id == selected_question_id:
                selected = body
        if selected_question_id is not None and (
                selected is None or selected["id"] != selected_question_id):
            return None
        body = homework.to_dict()
        body.update({
            "server_now": Question.iso(now),
            "is_late": late,
            "late": late,
            "questions": questions,
        })
        if selected is not None:
            body["question"] = selected
            body["saved_code"] = selected["saved_code"]
            body["saved_at"] = selected["saved_at"]
        else:
            body["question"] = None
            body["saved_code"] = None
            body["saved_at"] = None
        return body

    def _requested_question_id(self, data=None):
        raw = None
        if data is not None:
            raw = data.get("question_id")
        if raw in (None, ""):
            raw = request.args.get("question_id")
        if raw in (None, ""):
            return None, None
        if isinstance(raw, bool):
            return None, self.invalid({"question_id": "Question id must be a number."})
        try:
            return int(raw), None
        except (TypeError, ValueError):
            return None, self.invalid({"question_id": "Question id must be a number."})
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36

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

<<<<<<< HEAD
    def create_attempt(self, homework_id):
=======
    # ------------------------------------------------------------------ student endpoints
    def list_for_student(self):
        student_id = self.current_user.id
        now = clock.now()
        items = []
        for homework in HomeworkAssignment.list_for_student(student_id):
            body = homework.to_dict()
            late = homework.is_late(now)
            body.update({
                "is_late": late,
                "late": late,
                "question_count": len(homework.question_ids()),
            })
            items.append(body)
        return self.ok({"homework": items, "assignments": items})

    def detail(self, homework_id):
        homework, failure = self._homework_for_student(homework_id)
        if failure:
            return failure
        question_id, invalid = self._requested_question_id()
        if invalid:
            return invalid
        body = self._homework_body(homework, self.current_user.id, question_id)
        if body is None:
            return self.error("Question not found.", status=404)
        return self.ok(body)

    def question_detail(self, homework_id, question_id):
        homework, failure = self._homework_for_student(homework_id)
        if failure:
            return failure
        question = self._question_for(homework, question_id)
        if question is None:
            return self.error("Question not found.", status=404)
        number = (homework.question_ids().index(question.id) + 1)
        return self.ok(self._question_body(homework, self.current_user.id, number,
                                           question))

    def save_code(self, homework_id, question_id=None):
        """Persist draft work so leaving and returning restores the latest code (US-32)."""
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36
        homework, failure = self._homework_for_student(homework_id)
        if failure:
            return failure
        data, failure = self.json_body()
        if failure:
            return failure
<<<<<<< HEAD
        question, failure = self._resolve_question(homework, data)
        if failure:
            return failure
=======
        if question_id is None:
            question_id, invalid = self._requested_question_id(data)
            if invalid:
                return invalid
        question = self._question_for(homework, question_id)
        if question is None:
            if question_id is not None:
                return self.error("Question not found.", status=404)
            return self.error("This homework has no questions.", status=404)

        code = data.get("code")
        if not isinstance(code, str) or not code.strip():
            return self.invalid({"code": "Write some code before saving."})
        if len(code) > MAX_SNAPSHOT_CODE:
            return self.invalid({"code": "This code is too long to save."})

        snapshot = HomeworkSnapshot.create(homework.id, self.current_user.id,
                                           question.id, code, clock.now())
        return self.created(snapshot.to_dict())

    def create_attempt(self, homework_id, question_id=None):
        """Grade and record an attempt. Past the due date it is still accepted, as late."""
        homework, failure = self._homework_for_student(homework_id)
        if failure:
            return failure

        data, failure = self.json_body()
        if failure:
            return failure
        if question_id is None:
            question_id, invalid = self._requested_question_id(data)
            if invalid:
                return invalid
        question = self._question_for(homework, question_id)
        if question is None:
            if question_id is not None:
                return self.error("Question not found.", status=404)
            return self.error("This homework has no questions.", status=404)

>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36
        code = data.get("code")
        if not isinstance(code, str) or not code.strip():
            return self.invalid({"code": "Write some code first."})
        if len(code) > MAX_CODE:
            return self.invalid({"code": f"Code must be {MAX_CODE} characters or fewer."})

<<<<<<< HEAD
        now = clock.now()
        is_late = homework.is_late(now)
        HomeworkDraft.save_for(homework.id, self.current_user.id, question.id, code, now)

=======
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36
        try:
            tests, results = practice.grade(question, code)
        except Judge0Unavailable:
            return self.error("Could not run the code: the sandbox is not available right now.",
                              status=503)
        except Judge0Error as exc:
            return self.error(str(exc), status=502)

        if tests is None:
            return self.error("This question has no tests yet.")

<<<<<<< HEAD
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
=======
        now = clock.now()
        late = homework.is_late(now)
        student_id = self.current_user.id

        if any(result.status == INTERNAL_ERROR for result in results):
            with self.transaction():
                attempt = PracticeAttempt.create(
                    student_id, question.id, code, "error", None, len(tests),
                    attempted_at=now, homework_id=homework.id, is_late=late)
                HomeworkSnapshot.create(homework.id, student_id, question.id, code, now)
            body = {"message": "The sandbox could not finish this attempt. Please try again.",
                    "late": late}
            return self.error(body["message"], status=502)

        passed = sum(1 for result in results if result.status == ACCEPTED)
        with self.transaction():
            attempt = PracticeAttempt.create(
                student_id, question.id, code, "completed", passed, len(results),
                attempted_at=now, homework_id=homework.id, is_late=late)
            HomeworkSnapshot.create(homework.id, student_id, question.id, code, now)

        body = {
            "attempt": attempt.to_dict(),
            "late": late,
            "homework_id": homework.id,
            "due_at": HomeworkAssignment.iso(homework.due_at),
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36
            "results": [
                self._result_body(position, test, result)
                for position, (test, result) in enumerate(zip(tests, results), start=1)
            ],
<<<<<<< HEAD
        })
=======
        }
        return self.created(body)

    def attempts(self, homework_id):
        homework, failure = self._homework_for_student(homework_id)
        if failure:
            return failure
        rows = PracticeAttempt.list_for_homework(homework.id, self.current_user.id)
        return self.ok({"attempts": [attempt.to_dict() for attempt in rows]})

    # ------------------------------------------------------------------ teacher endpoints
    def list_for_teacher(self):
        items = []
        for homework in HomeworkAssignment.list_for_teacher(self.current_user.id):
            body = homework.to_dict()
            body["question_count"] = len(homework.question_ids())
            items.append(body)
        return self.ok({"homework": items, "assignments": items})

    def create_for_teacher(self):
        data, failure = self.json_body(allow_empty=True)
        if failure:
            return failure

        errors = {}
        title = data.get("title")
        if not isinstance(title, str) or not title.strip():
            errors["title"] = "A title is required."
        elif len(title.strip()) > MAX_TITLE:
            errors["title"] = f"The title must be {MAX_TITLE} characters or fewer."

        class_id = data.get("class_id")
        if isinstance(class_id, bool) or not isinstance(class_id, int):
            errors["class_id"] = "Choose a class."
        else:
            school_class = SchoolClass.find_by_id(class_id)
            if school_class is None or not school_class.is_owned_by(self.current_user):
                errors["class_id"] = "Choose one of your classes."

        due_at, message = parse_datetime(data.get("due_at"), "due_at")
        if message:
            errors["due_at"] = message
        elif due_at is None:
            errors["due_at"] = "A due date is required."

        raw_ids = data.get("question_ids")
        question_ids = []
        if not isinstance(raw_ids, list) or not raw_ids:
            errors["question_ids"] = "Add at least one question."
        else:
            for value in raw_ids:
                if isinstance(value, bool) or not isinstance(value, int):
                    errors["question_ids"] = "Question ids must be numbers."
                    break
                if Question.find_by_id(value) is None:
                    errors["question_ids"] = "One of the chosen questions does not exist."
                    break
                if value not in question_ids:
                    question_ids.append(value)

        if errors:
            return self.invalid(errors)

        with self.transaction():
            homework = HomeworkAssignment.create(self.current_user.id, class_id,
                                                 title.strip(), due_at)
            homework.set_questions(question_ids)
        body = homework.to_dict()
        body["question_ids"] = homework.question_ids()
        return self.created(body)
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36

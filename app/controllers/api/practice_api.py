"""JSON endpoints for the student practice bank (US-30). Students only."""
from flask import request

from app.controllers.base_controller import BaseController
from app.models.practice_attempt import PracticeAttempt
from app.models.practice_set import PracticeSet
from app.models.question import Question
from app.services import practice
from app.services.dashboard_data import best_practice_attempts
from app.services.judge0_client import Judge0Error, Judge0Unavailable
from app.services.sandbox import ACCEPTED, INTERNAL_ERROR

MAX_TOPIC = 120
MAX_CODE = 20000


class PracticeApiController(BaseController):
    @staticmethod
    def _summary(question, completed=False):
        return {
            "id": question.id,
            "title": question.title,
            "topic": question.topic,
            "difficulty": question.difficulty,
            "points": float(question.points),
            "completed": completed,
        }

    def list_questions(self):
        topic = (request.args.get("topic") or "").strip()
        difficulty = (request.args.get("difficulty") or "").strip()

        if len(topic) > MAX_TOPIC:
            return self.error(f"topic must be {MAX_TOPIC} characters or fewer.",
                              fields={"topic": "Too long."})
        if difficulty and difficulty not in Question.DIFFICULTIES:
            message = "difficulty must be one of: Easy, Medium, Hard."
            return self.error(message, fields={"difficulty": message})

        student_id = self.current_user.id
        questions = Question.list_practice(topic=topic or None,
                                           difficulty=difficulty or None,
                                           student_id=student_id)
        completed_ids = PracticeAttempt.completed_question_ids(student_id, practice_only=True)
        best = best_practice_attempts(student_id)
        summaries = []
        for question in questions:
            summary = self._summary(question, question.id in completed_ids)
            summary["best"] = best.get(question.id)
            summaries.append(summary)
        return self.ok({
            "questions": summaries,
            "topics": Question.practice_topics(student_id=student_id),
            "difficulties": list(Question.DIFFICULTIES),
        })

    def get_question(self, question_id):
        question = Question.find_practice_for_student(question_id, self.current_user.id)
        if question is None:
            return self.error("Question not found.", status=404)
        return self.ok(question.to_student_dict())

    def list_sets(self):
        """Practice sets a student may open: global sets plus their classes' sets."""
        student_id = self.current_user.id
        completed_ids = PracticeAttempt.completed_question_ids(student_id, practice_only=True)
        sets = []
        for practice_set in PracticeSet.list_for_student(student_id):
            questions = practice_set.questions()
            body = practice_set.to_dict()
            body.update({
                "question_count": len(questions),
                "completed_count": sum(1 for question in questions
                                       if question.id in completed_ids),
                "questions": [self._summary(question, question.id in completed_ids)
                              for question in questions],
            })
            sets.append(body)
        return self.ok({"sets": sets})

    def get_set(self, set_id):
        """One practice set with every question in order, for the workspace."""
        practice_set = PracticeSet.find_by_id(set_id)
        if practice_set is None:
            return self.error("Practice set not found.", status=404)
        student_id = self.current_user.id
        if not practice_set.is_available_to_student(student_id):
            return self.error("This practice set isn't assigned to any of your classes.",
                              status=403)
        completed_ids = PracticeAttempt.completed_question_ids(student_id, practice_only=True)
        questions = []
        for number, question in enumerate(practice_set.questions(), start=1):
            body = question.to_student_dict()
            body["number"] = number
            body["completed"] = question.id in completed_ids
            questions.append(body)
        body = practice_set.to_dict()
        body.update({
            "question_count": len(questions),
            "questions": questions,
            "question": questions[0] if questions else None,
        })
        return self.ok(body)

    def history(self):
        attempts = PracticeAttempt.history_for_student(self.current_user.id)
        passed = sum(1 for attempt in attempts if attempt["passed"])
        total = len(attempts)
        pass_rate = round(passed * 100.0 / total, 1) if total else 0.0
        return self.ok({
            "attempts": attempts,
            "summary": {"attempts": total, "passed": passed, "pass_rate": pass_rate},
        })

    @staticmethod
    def _result_body(position, test, result):
        body = {
            "position": position,
            "is_hidden": bool(test.is_hidden),
            "status": result.status,
        }
        # time and memory say nothing about a hidden test's data, so every test has them (#50)
        body.update({"time_ms": result.time_ms, "memory_kb": result.memory_kb})
        if not test.is_hidden:
            body.update({"stdout": result.stdout, "stderr": result.stderr})
        return body

    def create_attempt(self, question_id):
        question = Question.find_practice_for_student(question_id, self.current_user.id)
        if question is None:
            return self.error("Question not found.", status=404)

        data, failure = self.json_body()
        if failure:
            return failure
        code = data.get("code")
        if not isinstance(code, str) or not code.strip():
            return self.invalid({"code": "Write some code first."})
        if len(code) > MAX_CODE:
            return self.invalid({"code": f"Code must be {MAX_CODE} characters or fewer."})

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
            PracticeAttempt.create(self.current_user.id, question.id, code, "error", None,
                                   len(tests))
            return self.error("The sandbox could not finish this attempt. Please try again.",
                              status=502)

        passed = sum(1 for result in results if result.status == ACCEPTED)
        attempt = PracticeAttempt.create(self.current_user.id, question.id, code, "completed",
                                         passed, len(results))
        return self.created({
            "attempt": attempt.to_dict(),
            "results": [
                self._result_body(position, test, result)
                for position, (test, result) in enumerate(zip(tests, results), start=1)
            ],
        })

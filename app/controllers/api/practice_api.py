"""JSON endpoints for the student practice bank (US-30). Students only."""
from flask import request

from app.controllers.base_controller import BaseController
from app.models.question import Question

MAX_TOPIC = 120


class PracticeApiController(BaseController):
    @staticmethod
    def _summary(question):
        return {
            "id": question.id,
            "title": question.title,
            "topic": question.topic,
            "difficulty": question.difficulty,
            "points": float(question.points),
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

        questions = Question.list_practice(topic=topic or None,
                                           difficulty=difficulty or None)
        return self.ok({
            "questions": [self._summary(question) for question in questions],
            "topics": Question.practice_topics(),
            "difficulties": list(Question.DIFFICULTIES),
        })

    def get_question(self, question_id):
        question = Question.find_by_id(question_id)
        if question is None or question.exam_id is not None:
            return self.error("Question not found.", status=404)
        return self.ok(question.to_student_dict())

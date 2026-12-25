"""Middle parent for the teacher's exam, question and test-case APIs.

They all need "find this, and check the exam behind it belongs to the current user".
That used to be copied into exam_api.py, question_api.py and test_case_api.py.
BaseController -> ExamContentController -> ExamApiController (multilevel inheritance).
"""
from app.controllers.base_controller import BaseController
from app.models.exam import Exam
from app.models.question import Question
from app.models.test_case import TestCase

# Once any student has started an exam, archiving is the only way out (US-03/US-04).
STARTED_MESSAGE = "Students have started this exam. Archive it instead."
FIELD_LOCKED_MESSAGE = "Students have started this exam; this field can no longer change."
# #56: say what is locked, not "archive the whole exam", when one question or test is refused
STARTED_MESSAGES = {
    "question": "Students have started this exam, so its questions can no longer be removed.",
    "exam": "Students have started this exam, so questions can no longer be added.",
    "test": "Students have started this exam, so its test cases can no longer change.",
}


class ExamContentController(BaseController):
    def refuse_if_started(self, exam_id, field):
        """409 once a student has started the exam, else None (US-04).

        After a start, changing questions or tests would grade students on different
        tests, and deleting a question would erase their submissions with it
        (submissions.question_id is ON DELETE CASCADE).
        """
        exam = Exam.find_by_id(exam_id)
        if exam is not None and exam.has_started():
            message = STARTED_MESSAGES.get(field, STARTED_MESSAGE)
            return self.error(message, status=409, fields={field: message})
        return None

    def refuse_if_question_started(self, question_id, field):
        question = Question.find_by_id(question_id)
        return self.refuse_if_started(question.exam_id, field) if question else None

    def owned_exam(self, exam_id):
        return self.find_owned(Exam, exam_id, "Exam not found.",
                               "You do not have access to this exam.")

    def owned_question(self, question_id):
        question, failure = self.find_or_404(Question, question_id, "Question not found.")
        if failure:
            return None, failure
        if question.exam_id is None:
            # US-30: a teacher-owned practice question has no exam; its author owns it.
            if question.author_id != self.current_user.id:
                return None, self.error("You do not have access to this question.", status=403)
            return question, None
        exam = Exam.find_by_id(question.exam_id) if question.exam_id else None
        if exam is None:
            return None, self.error("Exam not found.", status=404)
        if not exam.is_owned_by(self.current_user):
            return None, self.error("You do not have access to this question.", status=403)
        return question, None

    def owned_test(self, test_id):
        test, failure = self.find_or_404(TestCase, test_id, "Test case not found.")
        if failure:
            return None, failure
        _, failure = self.owned_question(test.question_id)
        if failure:
            return None, failure
        return test, None

"""JSON endpoints for class discussion boards (US-34).

Only the class's enrolled students and its teacher may read or post. A student with an
active exam session is refused, so the board can never be used during an exam.
"""
from app.controllers.api.helpers import parse_number
from app.controllers.base_controller import BaseController
from app.models.discussion_post import DiscussionPost, MAX_BODY
from app.models.exam_session import ExamSession
from app.models.question import Question
from app.models.school_class import SchoolClass
from app.services import clock

CLASS_NOT_FOUND = "Class not found."
NO_ACCESS = "You do not have access to this class."
EXAM_BLOCKED = "Discussion is not available during an active exam."


class DiscussionApiController(BaseController):
    def _class_for_board(self, class_id):
        school_class = SchoolClass.find_by_id(class_id)
        if school_class is None:
            return None, self.error(CLASS_NOT_FOUND, status=404)
        user = self.current_user
        if user.role == "student":
            if not school_class.has_student(user.id):
                return None, self.error(NO_ACCESS, status=403)
            if ExamSession.active_for_student(user.id, clock.now()):
                return None, self.error(EXAM_BLOCKED, status=403)
        elif user.role == "teacher":
            if school_class.teacher_id != user.id:
                return None, self.error(NO_ACCESS, status=403)
        else:
            return None, self.error(NO_ACCESS, status=403)
        return school_class, None

    def list_posts(self, class_id):
        school_class, failure = self._class_for_board(class_id)
        if failure:
            return failure
        return self.ok({
            "class": school_class.to_dict(),
            "posts": [post.to_dict() for post in DiscussionPost.list_for_class(school_class.id)],
            "questions": Question.list_discussion_tags(school_class.id),
        })

    def create_post(self, class_id):
        school_class, failure = self._class_for_board(class_id)
        if failure:
            return failure

        data, failure = self.json_body()
        if failure:
            return failure
        body = data.get("body")
        if not isinstance(body, str) or not body.strip():
            return self.invalid({"body": "Write a message first."})
        body = body.strip()
        if len(body) > MAX_BODY:
            return self.invalid({"body": f"Message must be {MAX_BODY} characters or fewer."})

        raw_question = data.get("question_id")
        question_id = None
        if raw_question is not None:
            question_id, message = parse_number(raw_question, "question_id",
                                                integer=True, minimum=1)
            if message:
                return self.invalid({"question_id": message})
            if Question.find_by_id(question_id) is None:
                return self.invalid({"question_id": "Choose an existing question."})

        post = DiscussionPost.create(school_class.id, self.current_user.id, body, question_id)
        return self.created(post.to_dict())

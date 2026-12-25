"""JSON endpoints for class discussion boards (US-34).

Only the class's enrolled students and its teacher may read or post. A student with an
active exam session is refused, so the board can never be used during an exam.
A post can be answered (one level of replies), edited by its author, and deleted by its
author or by the class's teacher (#46).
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
POST_NOT_FOUND = "Post not found."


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

    def _post_body(self, post, school_class):
        """A post as JSON, with what the viewer may do to it."""
        body = post.to_dict()
        user = self.current_user
        body["can_edit"] = post.author_id == user.id
        body["can_delete"] = (post.author_id == user.id
                              or (user.role == "teacher" and school_class.teacher_id == user.id))
        return body

    def _post_for_change(self, post_id):
        """(post, class, None) when the viewer may reach this post's board, else an error."""
        post = DiscussionPost.find_by_id(post_id)
        if post is None:
            return None, None, self.error(POST_NOT_FOUND, status=404)
        school_class, failure = self._class_for_board(post.class_id)
        if failure:
            return None, None, failure
        return post, school_class, None

    def list_posts(self, class_id):
        school_class, failure = self._class_for_board(class_id)
        if failure:
            return failure
        return self.ok({
            "class": school_class.to_dict(),
            "posts": [self._post_body(post, school_class)
                      for post in DiscussionPost.list_for_class(school_class.id)],
            "questions": Question.list_discussion_tags(school_class.id),
        })

    @staticmethod
    def _read_body(data):
        body = data.get("body")
        if not isinstance(body, str) or not body.strip():
            return None, {"body": "Write a message first."}
        body = body.strip()
        if len(body) > MAX_BODY:
            return None, {"body": f"Message must be {MAX_BODY} characters or fewer."}
        return body, None

    def edit_post(self, post_id):
        post, school_class, failure = self._post_for_change(post_id)
        if failure:
            return failure
        if post.author_id != self.current_user.id:
            return self.error("Only the author can edit this post.", status=403)
        data, failure = self.json_body()
        if failure:
            return failure
        body, problems = self._read_body(data)
        if problems:
            return self.invalid(problems)
        return self.ok(self._post_body(post.edit(body), school_class))

    def delete_post(self, post_id):
        post, school_class, failure = self._post_for_change(post_id)
        if failure:
            return failure
        user = self.current_user
        is_author = post.author_id == user.id
        is_teacher = user.role == "teacher" and school_class.teacher_id == user.id
        if not (is_author or is_teacher):
            return self.error("You can delete only your own posts.", status=403)
        with self.transaction():
            post.remove()
            if not is_author:
                # a teacher removing a student's post is recorded, without the text
                self.audit("discussion.post_deleted", "class", school_class.id,
                           {"post_id": post.id, "author_id": post.author_id})
        return self.ok({"deleted": post.id})

    def create_post(self, class_id):
        school_class, failure = self._class_for_board(class_id)
        if failure:
            return failure

        data, failure = self.json_body()
        if failure:
            return failure
        body, problems = self._read_body(data)
        if problems:
            return self.invalid(problems)

        parent_id = None
        if data.get("parent_id") is not None:
            parent_id, message = parse_number(data.get("parent_id"), "parent_id",
                                              integer=True, minimum=1)
            if message:
                return self.invalid({"parent_id": message})
            parent = DiscussionPost.find_by_id(parent_id)
            if parent is None or parent.class_id != school_class.id:
                return self.invalid({"parent_id": "That post is no longer here."})
            if parent.parent_id is not None:
                parent_id = parent.parent_id        # replies stay one level deep

        raw_question = data.get("question_id")
        question_id = None
        if raw_question is not None:
            question_id, message = parse_number(raw_question, "question_id",
                                                integer=True, minimum=1)
            if message:
                return self.invalid({"question_id": message})
            if Question.find_by_id(question_id) is None:
                return self.invalid({"question_id": "Choose an existing question."})

        post = DiscussionPost.create(school_class.id, self.current_user.id, body, question_id,
                                     parent_id=parent_id)
        return self.created(self._post_body(post, school_class))

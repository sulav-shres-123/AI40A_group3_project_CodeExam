"""DiscussionPost: one message on a class discussion board (US-34).

A post belongs to one class and one author, and may link to a question. The timestamp
always comes from the server clock, never from the browser.
"""
from app.models.base_model import BaseModel
from app.services import clock

MAX_BODY = 2000

_SELECT = """
    SELECT dp.*, u.name AS author, u.role AS author_role, q.title AS question_title
    FROM discussion_posts dp
    JOIN users u ON u.id = dp.author_id
    LEFT JOIN questions q ON q.id = dp.question_id
"""


class DiscussionPost(BaseModel):
    TABLE = "discussion_posts"
    COLUMNS = ("id", "class_id", "author_id", "question_id", "parent_id", "body",
               "created_at", "edited_at", "author", "question_title", "author_role")
    OWNER_COLUMN = "author_id"
    ADMIN_OWNS_ALL = False
    DEFAULT_ORDER = "created_at, id"

    def __init__(self, id, class_id, author_id, question_id, body, created_at,
                 author=None, question_title=None, author_role=None, parent_id=None,
                 edited_at=None):
        self.id = id
        self.class_id = class_id
        self.author_id = author_id
        self.question_id = question_id
        self.parent_id = parent_id
        self.body = body
        self.created_at = created_at
        self.edited_at = edited_at
        self.author = author
        self.question_title = question_title
        self.author_role = author_role

    @classmethod
    def create(cls, class_id, author_id, body, question_id=None, parent_id=None):
        """Insert one post (or a reply to parent_id); created_at is always the server's
        current time."""
        if not isinstance(body, str) or not body.strip():
            raise ValueError("A discussion post needs a body")
        body = body.strip()
        if len(body) > MAX_BODY:
            raise ValueError(f"Discussion post must be {MAX_BODY} characters or fewer")
        return cls.insert(class_id=class_id, author_id=author_id, question_id=question_id,
                          parent_id=parent_id, body=body, created_at=clock.now())

    def edit(self, body):
        """Change the text; edited_at records when (server clock)."""
        body = (body or "").strip()
        if not body or len(body) > MAX_BODY:
            raise ValueError(f"A discussion post needs a body of at most {MAX_BODY} characters")
        self.save(body=body, edited_at=clock.now())
        return DiscussionPost.find_by_id(self.id)

    def remove(self):
        """Delete the post and every reply to it."""
        db = self.db()
        with db.transaction():
            db.execute("DELETE FROM discussion_posts WHERE parent_id = %s", (self.id,))
            db.execute("DELETE FROM discussion_posts WHERE id = %s", (self.id,))

    @classmethod
    def find_by_id(cls, record_id):
        return cls.from_row(cls.db().fetch_one(
            _SELECT + " WHERE dp.id = %s", (record_id,)))

    @classmethod
    def list_for_class(cls, class_id):
        """Every post in one class, oldest first, with author and optional question title."""
        return cls.from_rows(cls.db().fetch_all(
            _SELECT + " WHERE dp.class_id = %s ORDER BY dp.created_at, dp.id", (class_id,)))

    def to_dict(self):
        return {
            "id": self.id,
            "class_id": self.class_id,
            "author_id": self.author_id,
            "author": self.author,
            "author_role": self.author_role,
            "body": self.body,
            "question_id": self.question_id,
            "question_title": self.question_title,
            "parent_id": self.parent_id,
            "created_at": self.iso(self.created_at),
            "edited_at": self.iso(self.edited_at),
        }

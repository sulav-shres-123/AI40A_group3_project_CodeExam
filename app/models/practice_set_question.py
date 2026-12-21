"""PracticeSetQuestion model: one question in a teacher-authored practice set."""
from app.models.base_model import BaseModel


class PracticeSetQuestion(BaseModel):
    TABLE = "practice_set_questions"
    COLUMNS = ("id", "set_id", "question_id", "position")
    ADMIN_OWNS_ALL = False
    DEFAULT_ORDER = "position, id"

    def __init__(self, id, set_id, question_id, position):
        self.id = id
        self.set_id = set_id
        self.question_id = question_id
        self.position = position

    @classmethod
    def create(cls, set_id, question_id, position=None):
        if position is None:
            position = cls._next_position(set_id=set_id)
        return cls.insert(set_id=set_id, question_id=question_id, position=position)

    @classmethod
    def list_for_set(cls, set_id):
        return cls.find_all_where(set_id=set_id, order_by="position, id")

    @classmethod
    def find_for(cls, set_id, question_id):
        return cls.find_one_where(set_id=set_id, question_id=question_id)

    def to_dict(self):
        return {
            "id": self.id,
            "set_id": self.set_id,
            "question_id": self.question_id,
            "position": self.position,
        }

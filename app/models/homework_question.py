"""HomeworkQuestion model: one question in a homework assignment (US-31)."""
from app.models.base_model import BaseModel


class HomeworkQuestion(BaseModel):
    TABLE = "homework_questions"
    COLUMNS = ("id", "homework_id", "question_id", "position")
    ADMIN_OWNS_ALL = False
    DEFAULT_ORDER = "position, id"

    def __init__(self, id, homework_id, question_id, position):
        self.id = id
        self.homework_id = homework_id
        self.question_id = question_id
        self.position = position

    @classmethod
    def create(cls, homework_id, question_id, position=None):
        if position is None:
            position = cls._next_position(homework_id=homework_id)
        return cls.insert(homework_id=homework_id, question_id=question_id,
                          position=position)

    @classmethod
    def list_for_homework(cls, homework_id):
        return cls.find_all_where(homework_id=homework_id, order_by="position, id")

    @classmethod
    def find_for(cls, homework_id, question_id):
        return cls.find_one_where(homework_id=homework_id, question_id=question_id)

    def to_dict(self):
        return {
            "id": self.id,
            "homework_id": self.homework_id,
            "question_id": self.question_id,
            "position": self.position,
        }

"""Question model: one row of the questions table (US-04 add/edit/delete questions).

Finding, updating and deleting are inherited from BaseModel; update() changes only the
EDITABLE columns below.
"""
from app.models.base_model import BaseModel
from app.models.test_case import TestCase


class Question(BaseModel):
    TABLE = "questions"
    COLUMNS = ("id", "exam_id", "position", "title", "topic", "difficulty", "statement",
               "starter_code", "points", "cpu_limit", "memory_limit", "author_id", "source",
               "approved_at", "moderation_status", "rejection_reason",
               "similarity_enabled")
    EDITABLE = ("position", "title", "topic", "difficulty", "statement", "starter_code",
                "points", "cpu_limit", "memory_limit")  # update() is inherited and uses this
    SOURCES = ("teacher", "student")
    DIFFICULTIES = ("Easy", "Medium", "Hard")
    MODERATION_STATUSES = ("pending", "approved", "rejected")

    def __init__(self, id, exam_id, position, title, topic, difficulty, statement,
                 starter_code, points, cpu_limit, memory_limit, author_id, source, approved_at,
                 moderation_status=None, rejection_reason=None, similarity_enabled=0):
        self.id = id
        self.exam_id = exam_id
        self.position = position
        self.title = title
        self.topic = topic
        self.difficulty = difficulty
        self.statement = statement
        self.starter_code = starter_code
        self.points = points
        self.cpu_limit = cpu_limit
        self.memory_limit = memory_limit
        self.author_id = author_id
        self.source = source
        self.approved_at = approved_at
        self.moderation_status = moderation_status or "approved"
        self.rejection_reason = rejection_reason
        self.similarity_enabled = bool(similarity_enabled)

    # from_row, find_by_id, update, delete: inherited from BaseModel

    @classmethod
    def list_for_exam(cls, exam_id):
        return cls.find_all_where(order_by="position, id", exam_id=exam_id)

    @classmethod
    def next_position(cls, exam_id):
        return cls._next_position(exam_id=exam_id)

    @staticmethod
    def _practice_scope(student_id):
        """SQL + params for the practice bank (US-30).

        Without a student this is only exam-less questions. With a student it also
        includes questions from closed/archived exams assigned to that student's classes.
        Draft and published exams never enter the practice bank.
        """
        if student_id is None:
            return "moderation_status = 'approved' AND exam_id IS NULL", ()
        return (
            "(moderation_status = 'approved' AND (exam_id IS NULL OR exam_id IN ("
            "SELECT e.id FROM exams e"
            " JOIN exam_classes ec ON ec.exam_id = e.id"
            " JOIN class_students cs ON cs.class_id = ec.class_id"
            " WHERE cs.student_id = %s AND e.status IN ('closed', 'archived'))))",
            (student_id,),
        )

    @classmethod
    def list_practice(cls, topic=None, difficulty=None, student_id=None):
        """Practice-bank questions, optionally filtered by topic and difficulty."""
        scope, scope_params = cls._practice_scope(student_id)
        conditions = [scope]
        params = list(scope_params)
        if topic:
            conditions.append("topic = %s")
            params.append(topic)
        if difficulty:
            if difficulty not in cls.DIFFICULTIES:
                raise ValueError(f"Unknown question difficulty: {difficulty}")
            conditions.append("difficulty = %s")
            params.append(difficulty)
        rows = cls.db().fetch_all(
            "SELECT * FROM questions WHERE " + " AND ".join(conditions)
            + " ORDER BY topic, title, id", tuple(params))
        return cls.from_rows(rows)

    @classmethod
    def list_discussion_tags(cls, class_id):
        """Questions a class board may tag: practice questions plus closed/archived
        exam questions assigned to this class (US-34)."""
        rows = cls.db().fetch_all(
            """
            SELECT id, title FROM questions
            WHERE exam_id IS NULL OR exam_id IN (
                SELECT e.id FROM exams e
                JOIN exam_classes ec ON ec.exam_id = e.id
                WHERE ec.class_id = %s AND e.status IN ('closed', 'archived'))
            ORDER BY title, id
            """, (class_id,))
        return [{"id": row["id"], "title": row["title"]} for row in rows]

    @classmethod
    def find_practice_for_student(cls, question_id, student_id):
        """One accessible practice-bank question for a student, or None."""
        scope, scope_params = cls._practice_scope(student_id)
        row = cls.db().fetch_one(
            "SELECT * FROM questions WHERE id = %s AND " + scope,
            (question_id,) + scope_params)
        return cls.from_row(row)

    @classmethod
    def list_authored_practice(cls, teacher_id):
        """A teacher's own exam-less practice questions (US-30), newest first."""
        rows = cls.db().fetch_all(
            "SELECT * FROM questions WHERE exam_id IS NULL AND author_id = %s"
            " ORDER BY id DESC", (teacher_id,))
        return cls.from_rows(rows)

    @classmethod
    def list_authored_by_student(cls, student_id):
        """Every practice question a student submitted, with its moderation status (US-60)."""
        rows = cls.db().fetch_all(
            "SELECT * FROM questions WHERE exam_id IS NULL AND author_id = %s"
            " AND source = 'student' ORDER BY id DESC", (student_id,))
        return cls.from_rows(rows)

    @classmethod
    def list_pending_for_teacher(cls, teacher_id):
        """Pending student questions from students enrolled in this teacher's classes (US-61)."""
        rows = cls.db().fetch_all(
            """SELECT q.*, u.name AS author_name, u.email AS author_email
               FROM questions q
               JOIN users u ON u.id = q.author_id
               WHERE q.exam_id IS NULL AND q.source = 'student'
                 AND q.moderation_status = 'pending'
                 AND EXISTS (
                   SELECT 1 FROM class_students cs
                   JOIN classes c ON c.id = cs.class_id
                   WHERE cs.student_id = q.author_id AND c.teacher_id = %s)
               ORDER BY q.id""", (teacher_id,))
        return [{
            "question": cls.from_row(row),
            "author_name": row["author_name"],
            "author_email": row["author_email"],
        } for row in rows]

    @classmethod
    def list_moderated_for_teacher(cls, teacher_id, limit=30):
        """Student questions from this teacher's classes that were approved or rejected,
        newest first, so a handled item can still be found (#65)."""
        rows = cls.db().fetch_all(
            """SELECT q.*, u.name AS author_name
               FROM questions q
               JOIN users u ON u.id = q.author_id
               WHERE q.exam_id IS NULL AND q.source = 'student'
                 AND q.moderation_status IN ('approved', 'rejected')
                 AND EXISTS (
                   SELECT 1 FROM class_students cs
                   JOIN classes c ON c.id = cs.class_id
                   WHERE cs.student_id = q.author_id AND c.teacher_id = %s)
               ORDER BY q.id DESC LIMIT %s""", (teacher_id, int(limit)))
        return [{"question": cls.from_row(row), "author_name": row["author_name"]}
                for row in rows]

    @classmethod
    def practice_topics(cls, student_id=None):
        scope, params = cls._practice_scope(student_id)
        rows = cls.db().fetch_all(
            "SELECT DISTINCT topic FROM questions WHERE " + scope + " ORDER BY topic",
            params)
        return [row["topic"] for row in rows]

    @classmethod
    def count_practice(cls, student_id=None):
        scope, params = cls._practice_scope(student_id)
        row = cls.db().fetch_one(
            "SELECT COUNT(*) AS n FROM questions WHERE " + scope, params)
        return int(row["n"])

    @classmethod
    def delete_and_renumber(cls, question_id, exam_id):
        """Delete a question, then number the exam's remaining questions 1, 2, 3...
        with no gaps (US-04). Both happen in one transaction."""
        with cls.db().transaction():
            cls.delete(question_id)
            for number, question in enumerate(cls.list_for_exam(exam_id), start=1):
                if question.position != number:
                    question.save(position=number)

    @classmethod
    def create(cls, exam_id, author_id, title, statement, starter_code="",
               points=10, cpu_limit=1.0, memory_limit=262144, position=None,
               source="teacher", topic="General", difficulty="Medium",
               moderation_status=None, rejection_reason=None):
        if source not in cls.SOURCES:
            raise ValueError(f"Unknown question source: {source}")
        if difficulty not in cls.DIFFICULTIES:
            raise ValueError(f"Unknown question difficulty: {difficulty}")
        if moderation_status is None:
            moderation_status = "pending" if source == "student" else "approved"
        if moderation_status not in cls.MODERATION_STATUSES:
            raise ValueError(f"Unknown moderation status: {moderation_status}")
        if position is None:
            position = cls.next_position(exam_id)
        return cls.insert(exam_id=exam_id, position=position, title=title, topic=topic,
                          difficulty=difficulty, statement=statement, starter_code=starter_code,
                          points=points, cpu_limit=cpu_limit, memory_limit=memory_limit,
                          author_id=author_id, source=source, approved_at=None,
                          moderation_status=moderation_status,
                          rejection_reason=rejection_reason)

    def is_used_outside_exams(self):
        """True once a student has practised it, or it is in a homework."""
        used = self.db().fetch_one(
            """SELECT (SELECT COUNT(*) FROM practice_attempts WHERE question_id = %s)
                    + (SELECT COUNT(*) FROM homework_questions WHERE question_id = %s) AS n""",
            (self.id, self.id))
        return bool(used and int(used["n"]))

    def set_similarity_enabled(self, enabled):
        """Opt this question in/out of local similarity (the exam master switch still applies)."""
        return self.save(similarity_enabled=int(bool(enabled)))

    def to_dict(self):
        return {
            "id": self.id,
            "exam_id": self.exam_id,
            "position": self.position,
            "title": self.title,
            "topic": self.topic,
            "difficulty": self.difficulty,
            "statement": self.statement,
            "starter_code": self.starter_code,
            "points": float(self.points),
            "cpu_limit": float(self.cpu_limit),
            "memory_limit": self.memory_limit,
            "author_id": self.author_id,
            "source": self.source,
            "approved_at": self.iso(self.approved_at),
            "moderation_status": self.moderation_status,
            "rejection_reason": self.rejection_reason,
            "similarity_enabled": bool(self.similarity_enabled),
        }

    def to_student_dict(self):
        """The student view of a question. It must never include hidden tests."""
        return {
            "id": self.id,
            "title": self.title,
            "topic": self.topic,
            "difficulty": self.difficulty,
            "statement": self.statement,
            "starter_code": self.starter_code,
            "points": float(self.points),
            "sample_tests": [
                {"id": test.id, "stdin": test.stdin, "expected_output": test.expected_stdout}
                for test in TestCase.visible_for_question(self.id)
            ],
            "hidden_test_count": TestCase.hidden_count(self.id),
        }

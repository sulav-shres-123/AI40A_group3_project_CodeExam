"""SchoolClass model: one row of the classes table, plus its students (US-29).

Named SchoolClass because "class" is a Python keyword.
"""
from app.models.base_model import BaseModel

# Every list query uses this, so each class comes back with its teacher's name and size.
_SELECT = """
    SELECT c.*, u.name AS teacher_name,
           (SELECT COUNT(*) FROM class_students cs WHERE cs.class_id = c.id) AS student_count
    FROM classes c
    JOIN users u ON u.id = c.teacher_id
"""


class SchoolClass(BaseModel):
    def __init__(self, id, name, section, teacher_id, teacher_name=None, student_count=0):
        self.id = id
        self.name = name
        self.section = section
        self.teacher_id = teacher_id
        self.teacher_name = teacher_name
        self.student_count = int(student_count or 0)

    @classmethod
    def from_row(cls, row):
        if row is None:
            return None
        return cls(row["id"], row["name"], row["section"], row["teacher_id"],
                   row.get("teacher_name"), row.get("student_count", 0))

    @classmethod
    def create(cls, name, section, teacher_id):
        db = cls.db()
        with db.transaction():
            new_id = db.execute(
                "INSERT INTO classes (name, section, teacher_id) VALUES (%s, %s, %s)",
                (name, section, teacher_id))
        return cls.find_by_id(new_id)

    @classmethod
    def find_by_id(cls, class_id):
        return cls.from_row(cls.db().fetch_one(_SELECT + " WHERE c.id = %s", (class_id,)))

    @classmethod
    def find_by_name_section(cls, name, section):
        return cls.from_row(cls.db().fetch_one(
            _SELECT + " WHERE c.name = %s AND c.section = %s", (name, section)))

    @classmethod
    def list_all(cls):
        rows = cls.db().fetch_all(_SELECT + " ORDER BY c.name, c.section, c.id")
        return [cls.from_row(row) for row in rows]

    @classmethod
    def list_for_teacher(cls, teacher_id):
        rows = cls.db().fetch_all(
            _SELECT + " WHERE c.teacher_id = %s ORDER BY c.name, c.section, c.id", (teacher_id,))
        return [cls.from_row(row) for row in rows]

    @classmethod
    def delete(cls, class_id):
        """class_students rows go too (ON DELETE CASCADE)."""
        db = cls.db()
        with db.transaction():
            db.execute("DELETE FROM classes WHERE id = %s", (class_id,))

    def add_student(self, student_id):
        """Returns True if the student was added, False if they were already in the class."""
        if self.has_student(student_id):
            return False
        db = self.db()
        with db.transaction():
            # IGNORE: if two requests race, the primary key still keeps one row
            db.execute("INSERT IGNORE INTO class_students (class_id, student_id) VALUES (%s, %s)",
                       (self.id, student_id))
        return True

    def remove_student(self, student_id):
        db = self.db()
        with db.transaction():
            db.execute("DELETE FROM class_students WHERE class_id = %s AND student_id = %s",
                       (self.id, student_id))

    def student_ids(self):
        rows = self.db().fetch_all(
            "SELECT student_id FROM class_students WHERE class_id = %s ORDER BY student_id",
            (self.id,))
        return [row["student_id"] for row in rows]

    def has_student(self, student_id):
        return self.db().fetch_one(
            "SELECT 1 AS found FROM class_students WHERE class_id = %s AND student_id = %s",
            (self.id, student_id)) is not None

    def students(self):
        """The students in this class as {id, name, email} dicts (never password_hash)."""
        return self.db().fetch_all(
            """
            SELECT u.id, u.name, u.email
            FROM class_students cs JOIN users u ON u.id = cs.student_id
            WHERE cs.class_id = %s
            ORDER BY u.name, u.id
            """, (self.id,))

    def has_exams(self):
        """True if any exam is assigned to this class (then it can't be deleted)."""
        return self.db().fetch_one(
            "SELECT 1 AS found FROM exam_classes WHERE class_id = %s LIMIT 1",
            (self.id,)) is not None

    def is_owned_by(self, user):
        """The class's teacher may see it; admins may see any class."""
        return user is not None and (user.role == "admin" or self.teacher_id == user.id)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "section": self.section,
            "teacher_id": self.teacher_id,
            "teacher_name": self.teacher_name,
            "student_count": self.student_count,
        }

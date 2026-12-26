"""SchoolClass model: one row of the classes table, plus its students (US-29).

Named SchoolClass because "class" is a Python keyword. Creating, deleting and the
ownership check are inherited from BaseModel. Reading is overridden, because a class
is always read together with its teacher's name and its size (a JOIN).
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
    TABLE = "classes"
    COLUMNS = ("id", "name", "section", "teacher_id", "teacher_name", "student_count")
    OWNER_COLUMN = "teacher_id"               # is_owned_by() inherited: the teacher, or any admin

    def __init__(self, id, name, section, teacher_id, teacher_name=None, student_count=0):
        self.id = id
        self.name = name
        self.section = section
        self.teacher_id = teacher_id
        self.teacher_name = teacher_name
        self.student_count = int(student_count or 0)

    # from_row, delete (class_students rows go too, ON DELETE CASCADE), is_owned_by: inherited

    @classmethod
    def create(cls, name, section, teacher_id):
        return cls.insert(name=name, section=section, teacher_id=teacher_id)

    # ---- overrides: a class is always read with its teacher's name and size (JOIN) ----
    @classmethod
    def find_by_id(cls, class_id):
        return cls.from_row(cls.db().fetch_one(_SELECT + " WHERE c.id = %s", (class_id,)))

    @classmethod
    def list_all(cls):
        return cls.from_rows(cls.db().fetch_all(_SELECT + " ORDER BY c.name, c.section, c.id"))

    @classmethod
    def find_by_name_section(cls, name, section):
        return cls.from_row(cls.db().fetch_one(
            _SELECT + " WHERE c.name = %s AND c.section = %s", (name, section)))

    @classmethod
    def names_by_user(cls):
        """{user id: ["SE A", ...]}: every class a student is in or a teacher teaches."""
        names = {}
        for row in cls.db().fetch_all(
                """SELECT cs.student_id AS user_id, c.name, c.section
                   FROM class_students cs JOIN classes c ON c.id = cs.class_id
                   UNION ALL
                   SELECT c.teacher_id, c.name, c.section FROM classes c
                   ORDER BY name, section"""):
            names.setdefault(row["user_id"], []).append(f"{row['name']} {row['section']}")
        return names

    @classmethod
    def list_for_teacher(cls, teacher_id):
        return cls.from_rows(cls.db().fetch_all(
            _SELECT + " WHERE c.teacher_id = %s ORDER BY c.name, c.section, c.id", (teacher_id,)))

    @classmethod
    def list_for_student(cls, student_id):
        """The classes a student is in, each with its teacher's name (student dashboard)."""
        return cls.from_rows(cls.db().fetch_all(
            _SELECT + " WHERE c.id IN (SELECT class_id FROM class_students WHERE student_id = %s)"
                      " ORDER BY c.name, c.section, c.id", (student_id,)))

    @classmethod
    def teacher_teaches_student(cls, teacher_id, student_id):
        """True if the student is enrolled in one of this teacher's classes (US-61)."""
        if student_id is None:
            return False
        return cls.db().fetch_one(
            """SELECT 1 AS found FROM class_students cs
               JOIN classes c ON c.id = cs.class_id
               WHERE c.teacher_id = %s AND cs.student_id = %s LIMIT 1""",
            (teacher_id, student_id)) is not None

    # ---- its students (the class_students table) ----
    def add_student(self, student_id):
        """Returns True if the student was added, False if they were already in the class."""
        if self.has_student(student_id):
            return False
        # IGNORE: if two requests race, the primary key still keeps one row
        self._write("INSERT IGNORE INTO class_students (class_id, student_id) VALUES (%s, %s)",
                    (self.id, student_id))
        return True

    def remove_student(self, student_id):
        self._write("DELETE FROM class_students WHERE class_id = %s AND student_id = %s",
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
        """The students in this class as {id, name, email, active} dicts (never password_hash)."""
        rows = self.db().fetch_all(
            """
            SELECT u.id, u.name, u.email, u.active
            FROM class_students cs JOIN users u ON u.id = cs.student_id
            WHERE cs.class_id = %s
            ORDER BY u.name, u.id
            """, (self.id,))
        for row in rows:
            row["active"] = bool(row["active"])
        return rows

    def has_exams(self):
        """True if any exam is assigned to this class (then it can't be deleted)."""
        return self.db().fetch_one(
            "SELECT 1 AS found FROM exam_classes WHERE class_id = %s LIMIT 1",
            (self.id,)) is not None

    def has_homework(self):
        """True if any homework is assigned to this class (then it can't be deleted)."""
        return self.db().fetch_one(
            "SELECT 1 AS found FROM homework_assignments WHERE class_id = %s LIMIT 1",
            (self.id,)) is not None

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "section": self.section,
            "teacher_id": self.teacher_id,
            "teacher_name": self.teacher_name,
            "student_count": self.student_count,
            # A class with exams can't be deleted; the admin page disables Delete for it.
            "has_exams": self.has_exams(),
        }

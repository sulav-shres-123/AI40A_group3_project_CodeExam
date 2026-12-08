"""Parent of every model.

A child model only describes itself:
  TABLE          its table                                  e.g. "questions"
  COLUMNS        its constructor's arguments, in order      e.g. ("id", "exam_id", ...)
  EDITABLE       the columns update() may change            e.g. ("title", "points")
  OWNER_COLUMN   which column says who owns a row           e.g. "teacher_id"
  ADMIN_OWNS_ALL whether admins count as owners of every row
  DEFAULT_ORDER  how list_all() sorts                       e.g. "name, id"
and writes to_dict(). Reading, inserting, updating, deleting, counting, ownership and
date formatting are inherited from here.

Table, column and ORDER BY names only ever come from these class constants (code), never
from a request, so putting them into the SQL text is safe. Values always go through %s.
"""
from abc import ABC, abstractmethod

from app.database import get_db


class BaseModel(ABC):
    TABLE = None
    COLUMNS = ()
    EDITABLE = ()
    OWNER_COLUMN = None
    ADMIN_OWNS_ALL = True
    DEFAULT_ORDER = "id"

    # ------------------------------------------------------------------ database
    @staticmethod
    def db():
        return get_db()

    @classmethod
    def _table(cls):
        if cls.TABLE is None:
            raise NotImplementedError(f"{cls.__name__} does not set TABLE")
        return cls.TABLE

    @classmethod
    def _write(cls, sql, params=()):
        """One INSERT/UPDATE/DELETE. Commits on its own, or joins a transaction that is
        already open. Returns the new id for an INSERT."""
        db = cls.db()
        with db.transaction():
            return db.execute(sql, params)

    @classmethod
    def _check_columns(cls, names):
        unknown = [name for name in names if name not in cls.COLUMNS]
        if unknown:
            raise ValueError(f"{cls.__name__} has no column {', '.join(unknown)}")

    @classmethod
    def _where(cls, conditions):
        """{"exam_id": 3, "is_hidden": 0} -> (" WHERE exam_id = %s AND is_hidden = %s", (3, 0))"""
        if not conditions:
            return "", ()
        cls._check_columns(conditions)
        clause = " AND ".join(f"{name} = %s" for name in conditions)
        return " WHERE " + clause, tuple(conditions.values())

    # ------------------------------------------------------------------ rows -> objects
    @classmethod
    def from_row(cls, row):
        """A database row (dict) as an object, or None. Template method: calls _build()."""
        if row is None:
            return None
        return cls._build(row)

    @classmethod
    def from_rows(cls, rows):
        return [cls.from_row(row) for row in rows]

    @classmethod
    def _build(cls, row):
        """Default: pass every COLUMNS value to the constructor by name.
        Override it when a value has to be converted first (see AuditLog)."""
        return cls(**{name: row.get(name) for name in cls.COLUMNS})

    # ------------------------------------------------------------------ reading
    @classmethod
    def find_by_id(cls, record_id):
        return cls.find_one_where(id=record_id)

    @classmethod
    def find_one_where(cls, **conditions):
        where, params = cls._where(conditions)
        return cls.from_row(cls.db().fetch_one(f"SELECT * FROM {cls._table()}{where}", params))

    @classmethod
    def find_all_where(cls, order_by=None, limit=None, **conditions):
        where, params = cls._where(conditions)
        sql = f"SELECT * FROM {cls._table()}{where} ORDER BY {order_by or cls.DEFAULT_ORDER}"
        if limit is not None:
            sql += " LIMIT %s"
            params += (int(limit),)
        return cls.from_rows(cls.db().fetch_all(sql, params))

    @classmethod
    def list_all(cls):
        return cls.find_all_where()

    @classmethod
    def count_where(cls, **conditions):
        where, params = cls._where(conditions)
        row = cls.db().fetch_one(f"SELECT COUNT(*) AS n FROM {cls._table()}{where}", params)
        return int(row["n"])

    @classmethod
    def exists_where(cls, **conditions):
        where, params = cls._where(conditions)
        return cls.db().fetch_one(
            f"SELECT 1 AS found FROM {cls._table()}{where} LIMIT 1", params) is not None

    @classmethod
    def _next_position(cls, **conditions):
        """1 + the highest position among the matching rows (1 if there are none)."""
        where, params = cls._where(conditions)
        row = cls.db().fetch_one(
            f"SELECT COALESCE(MAX(position), 0) AS last FROM {cls._table()}{where}", params)
        return int(row["last"]) + 1

    # ------------------------------------------------------------------ writing
    @classmethod
    def insert(cls, **values):
        """INSERT one row and return it as an object."""
        cls._check_columns(values)
        columns = ", ".join(values)
        marks = ", ".join(["%s"] * len(values))
        new_id = cls._write(f"INSERT INTO {cls._table()} ({columns}) VALUES ({marks})",
                            tuple(values.values()))
        return cls.find_by_id(new_id)

    def save(self, **changes):
        """UPDATE the given columns of this row, then reload it from the database."""
        if not changes:
            return self
        self._check_columns(changes)
        assignments = ", ".join(f"{name} = %s" for name in changes)
        self._write(f"UPDATE {self._table()} SET {assignments} WHERE id = %s",
                    (*changes.values(), self.id))
        return self.reload()

    def update(self, **fields):
        """Change the EDITABLE columns that were given. None means "leave it alone".
        A child overrides this when it needs different rules (see Exam, TestCase)."""
        changes = {name: fields[name] for name in self.EDITABLE if fields.get(name) is not None}
        return self.save(**changes)

    def reload(self):
        """Copy the current database values into this object."""
        fresh = self.find_by_id(self.id)
        self.__dict__.update(fresh.__dict__)
        return self

    @classmethod
    def delete(cls, record_id):
        cls._write(f"DELETE FROM {cls._table()} WHERE id = %s", (record_id,))

    # ------------------------------------------------------------------ ownership
    def is_owned_by(self, user):
        """True if user owns this row (OWNER_COLUMN == user.id), or is an admin when
        ADMIN_OWNS_ALL. A model with no OWNER_COLUMN is owned by nobody."""
        if user is None or self.OWNER_COLUMN is None:
            return False
        if self.ADMIN_OWNS_ALL and user.role == "admin":
            return True
        return getattr(self, self.OWNER_COLUMN) == user.id

    # ------------------------------------------------------------------ JSON
    @staticmethod
    def iso(value):
        """A datetime as ISO-8601 text for JSON, or None."""
        return value.isoformat() if value is not None else None

    @abstractmethod
    def to_dict(self):
        """Child: the object as a dict that is safe to send as JSON."""

    def __repr__(self):
        return f"<{type(self).__name__} id={getattr(self, 'id', None)}>"

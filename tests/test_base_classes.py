"""Parent classes and inheritance (refactor, no story)."""
from types import SimpleNamespace

import pytest

from app.models.base_model import BaseModel

TEACHER_7 = SimpleNamespace(id=7, role="teacher")
TEACHER_8 = SimpleNamespace(id=8, role="teacher")
ADMIN_1 = SimpleNamespace(id=1, role="admin")


class _Note(BaseModel):
    """A made-up model for testing the parent without a database."""
    TABLE = "notes"
    COLUMNS = ("id", "title", "teacher_id")
    OWNER_COLUMN = "teacher_id"

    def __init__(self, id, title, teacher_id):
        self.id, self.title, self.teacher_id = id, title, teacher_id

    def to_dict(self):
        return {"id": self.id, "title": self.title}


class _PrivateNote(_Note):
    ADMIN_OWNS_ALL = False


# ---------- BaseModel on its own ----------

def test_base_model_cannot_be_created_on_its_own():
    with pytest.raises(TypeError):          # to_dict is abstract
        BaseModel()


def test_iso():
    from datetime import datetime
    assert BaseModel.iso(None) is None
    assert BaseModel.iso(datetime(2026, 12, 10, 9, 30)) == "2026-12-10T09:30:00"


def test_from_row_builds_the_child_from_its_columns():
    note = _Note.from_row({"id": 3, "title": "Hi", "teacher_id": 7, "extra": "ignored"})
    assert isinstance(note, _Note)
    assert (note.id, note.title, note.teacher_id) == (3, "Hi", 7)
    assert _Note.from_row(None) is None
    assert [n.id for n in _Note.from_rows([{"id": 1}, {"id": 2}])] == [1, 2]


def test_where_uses_placeholders_and_only_known_columns():
    assert _Note._where({}) == ("", ())
    assert _Note._where({"teacher_id": 7, "title": "x"}) == \
        (" WHERE teacher_id = %s AND title = %s", (7, "x"))
    with pytest.raises(ValueError):
        _Note._where({"password": "x"})


def test_owner_and_admin_rules():
    note = _Note(1, "t", teacher_id=7)
    assert note.is_owned_by(TEACHER_7)
    assert not note.is_owned_by(TEACHER_8)
    assert note.is_owned_by(ADMIN_1)                       # ADMIN_OWNS_ALL = True
    assert not _PrivateNote(1, "t", 7).is_owned_by(ADMIN_1)  # child turned it off
    assert not note.is_owned_by(None)


def test_a_model_without_a_table_refuses_sql():
    class _NoTable(_Note):
        TABLE = None
    with pytest.raises(NotImplementedError):
        _NoTable._table()

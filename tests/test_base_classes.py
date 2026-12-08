"""Parent classes and inheritance (refactor, no story)."""
from types import SimpleNamespace

import pytest

import app.models.test_case as test_case_model      # module import: pytest would otherwise
from app.models.audit_log import AuditLog           # try to collect a class named TestCase
from app.models.base_model import BaseModel
from app.models.exam import Exam
from app.models.exam_session import ExamSession
from app.models.question import Question
from app.models.school_class import SchoolClass
from app.models.user import User
from tests.conftest import STUDENT

CaseModel = test_case_model.TestCase      # a name not starting with "Test", so pytest skips it
ALL_MODELS = [AuditLog, Exam, ExamSession, Question, SchoolClass, CaseModel, User]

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


# ---------- account models inherit (User, SchoolClass, AuditLog) ----------

@pytest.mark.parametrize("model, method", [
    (User, "find_by_id"), (User, "list_all"), (User, "from_row"), (User, "delete"),
    (SchoolClass, "delete"), (SchoolClass, "is_owned_by"), (SchoolClass, "from_row"),
    (AuditLog, "find_all_where"), (AuditLog, "from_row"),
])
def test_inherited_from_base_model_not_rewritten(model, method):
    assert method not in vars(model)          # the child has no copy of its own
    assert hasattr(model, method)             # but it can still use it


@pytest.mark.parametrize("model, method", [
    (SchoolClass, "find_by_id"), (SchoolClass, "list_all"),
    (AuditLog, "_build"), (AuditLog, "save"), (AuditLog, "delete"),
])
def test_overridden_on_purpose(model, method):
    assert method in vars(model)


def test_audit_log_is_append_only():
    with pytest.raises(PermissionError):
        AuditLog.delete(1)
    row = AuditLog(1, 1, "x", "user", 1, None, None)
    with pytest.raises(PermissionError):
        row.save(action="changed")


def test_audit_log_decodes_json_details_then_lets_the_parent_build():
    row = AuditLog.from_row({"id": 1, "actor_id": 2, "action": "a", "target_type": "user",
                             "target_id": 3, "details": '{"role": "teacher"}', "created_at": None})
    assert row.details == {"role": "teacher"}


def test_user_save_writes_and_reloads(app, user_id):
    with app.app_context():
        user = User.find_by_id(user_id(STUDENT))
        user.set_role("teacher")
        assert user.role == "teacher"
        assert User.find_by_id(user.id).role == "teacher"


# ---------- exam models inherit (Exam, ExamSession, Question, TestCase) ----------

@pytest.mark.parametrize("model", ALL_MODELS)
def test_every_model_inherits_base_model(model):
    assert issubclass(model, BaseModel)
    assert model.TABLE and "id" in model.COLUMNS


@pytest.mark.parametrize("model, method", [
    (Exam, "find_by_id"), (Exam, "from_row"), (Exam, "delete"), (Exam, "is_owned_by"),
    (ExamSession, "find_by_id"), (ExamSession, "from_row"), (ExamSession, "is_owned_by"),
    (Question, "find_by_id"), (Question, "from_row"), (Question, "update"), (Question, "delete"),
    (CaseModel, "find_by_id"), (CaseModel, "from_row"), (CaseModel, "delete"),
])
def test_exam_side_inherits(model, method):
    assert method not in vars(model)
    assert hasattr(model, method)


@pytest.mark.parametrize("model, method", [(Exam, "update"), (CaseModel, "update")])
def test_exam_side_overrides(model, method):
    assert method in vars(model)


def test_sessions_belong_only_to_their_student():
    session = ExamSession(1, 1, 7, None, None, 1, 0, "active", None)
    assert session.is_owned_by(TEACHER_7)       # id 7 is the session's student here
    assert not session.is_owned_by(TEACHER_8)
    assert not session.is_owned_by(ADMIN_1)     # ADMIN_OWNS_ALL = False


def test_exams_belong_to_their_teacher_and_admins():
    exam = Exam(1, "Midterm", 7, 60, None, None, "python", "draft")
    assert exam.is_owned_by(TEACHER_7)
    assert exam.is_owned_by(ADMIN_1)
    assert not exam.is_owned_by(TEACHER_8)

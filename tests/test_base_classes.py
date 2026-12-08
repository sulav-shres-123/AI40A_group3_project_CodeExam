"""Parent classes and inheritance (refactor, no story)."""
from types import SimpleNamespace

import pytest

# Module imports for anything named Test...: pytest would try to collect it as a test class.
import app.controllers.api.exam_api as exam_api_module
import app.controllers.api.question_api as question_api_module
import app.controllers.api.test_case_api as test_case_api_module
import app.models.test_case as test_case_model
from app.controllers.admin_controller import AdminController
from app.controllers.api.admin_api import AdminApiController
from app.controllers.api.class_api import ClassApiController
from app.controllers.api.exam_api import ExamApiController
from app.controllers.api.exam_content_controller import ExamContentController
from app.controllers.api.question_api import QuestionApiController
from app.controllers.api.run_api import RunApiController
from app.controllers.api.session_question_api import SessionQuestionApiController
from app.controllers.api.student_exam_api import StudentExamApiController
from app.controllers.auth_controller import AuthController
from app.controllers.base_controller import BaseController
from app.controllers.main_controller import MainController
from app.controllers.student_controller import StudentController
from app.controllers.teacher_controller import TeacherController
from app.models.audit_log import AuditLog
from app.models.base_model import BaseModel
from app.models.exam import Exam
from app.models.exam_session import ExamSession
from app.models.question import Question
from app.models.school_class import SchoolClass
from app.models.user import User
from tests.conftest import STUDENT

CaseModel = test_case_model.TestCase      # names not starting with "Test", so pytest skips them
CaseApiController = test_case_api_module.TestCaseApiController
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


# ---------- BaseController and ExamContentController ----------

class _Missing:
    """A stand-in model whose find_by_id finds nothing."""
    @classmethod
    def find_by_id(cls, record_id):
        return None


class _Found:
    """A stand-in model whose find_by_id always finds a note owned by teacher 7."""
    @classmethod
    def find_by_id(cls, record_id):
        return _Note(record_id, "t", teacher_id=7)


@pytest.mark.parametrize("body", [[1, 2], "text", None])
def test_json_body_refuses_anything_but_an_object(app, body):
    with app.test_request_context(json=body):
        data, failure = BaseController().json_body()
        response, status = failure
        assert data is None and status == 400
        assert response.get_json()["message"] == "Send a JSON object."


def test_json_body_allow_empty(app):
    with app.test_request_context():
        assert BaseController().json_body(allow_empty=True) == ({}, None)


def test_json_body_returns_the_object(app):
    with app.test_request_context(json={"title": "Midterm"}):
        assert BaseController().json_body() == ({"title": "Midterm"}, None)


def test_reply_helpers(app):
    controller = BaseController()
    with app.test_request_context():
        assert controller.created({"id": 1}).status_code == 201
        assert controller.ok([1], status=409).status_code == 409
        assert controller.no_content() == ("", 204)
        response, status = controller.invalid({"title": "Required."})
        assert status == 400 and response.get_json()["fields"] == {"title": "Required."}


def test_find_or_404_and_find_owned_work_for_any_model(app):
    from flask import g
    controller = BaseController()
    with app.test_request_context():
        _, (_, status) = controller.find_or_404(_Missing, 1, "Nope.")
        assert status == 404
        g.user = TEACHER_8
        _, (_, status) = controller.find_owned(_Found, 1, "Nope.", "Not yours.")
        assert status == 403
        g.user = TEACHER_7
        record, failure = controller.find_owned(_Found, 1, "Nope.", "Not yours.")
        assert failure is None and record.id == 1


def test_current_user_and_is_admin(app):
    from flask import g
    controller = BaseController()
    with app.test_request_context():
        assert controller.current_user is None and not controller.is_admin
        g.user = ADMIN_1
        assert controller.current_user is ADMIN_1 and controller.is_admin


def test_exam_content_controller_is_a_middle_parent():
    assert issubclass(ExamContentController, BaseController)
    for method in ("owned_exam", "owned_question", "owned_test"):
        assert method in vars(ExamContentController)       # defined once, here
        assert method not in vars(BaseController)


def test_owned_checks_answer_404_for_missing_records(app):
    from flask import g
    controller = ExamContentController()
    with app.test_request_context():
        g.user = TEACHER_7
        for check, message in ((controller.owned_exam, "Exam not found."),
                               (controller.owned_question, "Question not found."),
                               (controller.owned_test, "Test case not found.")):
            record, (response, status) = check(999999)
            assert record is None and status == 404
            assert response.get_json()["message"] == message


# ---------- page, admin and class controllers inherit ----------

@pytest.mark.parametrize("controller", [
    AdminController, AuthController, MainController, StudentController, TeacherController,
    AdminApiController, ClassApiController])
def test_controllers_inherit_base_controller(controller):
    assert issubclass(controller, BaseController)


@pytest.mark.parametrize("controller", [
    AdminController, AuthController, MainController, StudentController, TeacherController,
    AdminApiController, ClassApiController])
def test_controllers_do_not_rewrite_the_parent_helpers(controller):
    for helper in ("render", "ok", "error", "json_body", "find_or_404", "find_owned",
                   "transaction", "audit", "current_user"):
        assert helper not in vars(controller)


# ---------- exam-side API controllers inherit ----------

@pytest.mark.parametrize("controller", [ExamApiController, QuestionApiController,
                                        CaseApiController])
def test_exam_content_controllers_are_three_levels_deep(controller):
    # BaseController -> ExamContentController -> controller  (multilevel inheritance)
    assert controller.__mro__[1] is ExamContentController
    assert controller.__mro__[2] is BaseController
    for method in ("owned_exam", "owned_question", "owned_test"):
        assert method not in vars(controller)          # used, not copied


@pytest.mark.parametrize("controller", [RunApiController, SessionQuestionApiController,
                                        StudentExamApiController])
def test_other_api_controllers_inherit_base_controller(controller):
    assert controller.__mro__[1] is BaseController


@pytest.mark.parametrize("module, name", [
    (exam_api_module, "_owned_exam"),
    (question_api_module, "_owned_exam"), (question_api_module, "_owned_question"),
    (test_case_api_module, "_owned_question"), (test_case_api_module, "_owned_test"),
])
def test_copied_ownership_helpers_are_gone(module, name):
    assert not hasattr(module, name)

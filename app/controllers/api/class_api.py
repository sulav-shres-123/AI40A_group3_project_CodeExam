"""JSON endpoints for classes, sections and class membership (US-29).

Admins create and delete classes and choose who is in them. A teacher can see
only the classes they teach ("My Classes"); an admin can see every class.
Every change writes an audit_log row in the same transaction.
"""
import pymysql
from flask import g, jsonify, request

from app.controllers.api.helpers import error, parse_number
from app.database import get_db
from app.models.audit_log import AuditLog
from app.models.school_class import SchoolClass
from app.models.user import User
from app.services.roster import RosterError, enroll, parse_roster

MAX_NAME = 120
MAX_SECTION = 40
HAS_EXAMS = "This class has exams assigned."


def _find_class(class_id):
    school_class = SchoolClass.find_by_id(class_id)
    if school_class is None:
        return None, error("Class not found.", status=404)
    return school_class, None


def _read_text(data, field, maximum, errors):
    value = data.get(field)
    if not isinstance(value, str) or not value.strip():
        errors[field] = "This field is required."
        return None
    value = value.strip()
    if len(value) > maximum:
        errors[field] = f"Must be {maximum} characters or fewer."
        return None
    return value


def _read_user_id(data, field, errors):
    if field not in data:
        errors[field] = "This field is required."
        return None
    number, message = parse_number(data[field], field, integer=True, minimum=1)
    if message:
        errors[field] = message
    return number


class ClassApiController:
    def list_classes(self):
        if g.user.role == "admin":
            classes = SchoolClass.list_all()
        else:
            classes = SchoolClass.list_for_teacher(g.user.id)
        return jsonify([school_class.to_dict() for school_class in classes])

    def get_class(self, class_id):
        school_class, failure = _find_class(class_id)
        if failure:
            return failure
        if not school_class.is_owned_by(g.user):
            return error("You do not have access to this class.", status=403)
        body = school_class.to_dict()
        body["students"] = school_class.students()
        return jsonify(body)

    def create(self):
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return error("Send a JSON object.")

        errors = {}
        name = _read_text(data, "name", MAX_NAME, errors)
        section = _read_text(data, "section", MAX_SECTION, errors)
        teacher_id = _read_user_id(data, "teacher_id", errors)
        if teacher_id is not None:
            teacher = User.find_by_id(teacher_id)
            if teacher is None or teacher.role != "teacher" or not teacher.active:
                errors["teacher_id"] = "Must be an active teacher."
        if not errors and SchoolClass.find_by_name_section(name, section):
            errors["section"] = "A class with this name and section already exists."
        if errors:
            return error("Please fix the highlighted fields.", fields=errors)

        try:
            with get_db().transaction():
                school_class = SchoolClass.create(name, section, teacher_id)
                AuditLog.write(g.user.id, "class.created", "class", school_class.id,
                               {"name": name, "section": section, "teacher_id": teacher_id})
        except pymysql.err.IntegrityError:
            # Someone else created the same name + section a moment ago.
            return error("A class with this name and section already exists.",
                         fields={"section": "Already exists."})
        response = jsonify(school_class.to_dict())
        response.status_code = 201
        return response

    def delete(self, class_id):
        school_class, failure = _find_class(class_id)
        if failure:
            return failure
        if school_class.has_exams():
            return error(HAS_EXAMS, status=409)
        try:
            with get_db().transaction():
                SchoolClass.delete(school_class.id)
                AuditLog.write(g.user.id, "class.deleted", "class", school_class.id,
                               {"name": school_class.name, "section": school_class.section})
        except pymysql.err.IntegrityError:
            # An exam was assigned between the check and the delete (exam_classes is RESTRICT).
            return error(HAS_EXAMS, status=409)
        return "", 204

    def add_student(self, class_id):
        school_class, failure = _find_class(class_id)
        if failure:
            return failure

        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return error("Send a JSON object.")
        errors = {}
        student_id = _read_user_id(data, "student_id", errors)
        if student_id is not None:
            student = User.find_by_id(student_id)
            if student is None or student.role != "student":
                errors["student_id"] = "Must be a student."
        if errors:
            return error("Please fix the highlighted fields.", fields=errors)

        with get_db().transaction():
            if school_class.add_student(student_id):     # False if already in the class
                AuditLog.write(g.user.id, "class.student_added", "class", school_class.id,
                               {"student_id": student_id})

        body = SchoolClass.find_by_id(school_class.id).to_dict()
        body["students"] = school_class.students()
        return jsonify(body)

    def remove_student(self, class_id, student_id):
        school_class, failure = _find_class(class_id)
        if failure:
            return failure
        if not school_class.has_student(student_id):
            return error("That student is not in this class.", status=404)
        with get_db().transaction():
            school_class.remove_student(student_id)
            AuditLog.write(g.user.id, "class.student_removed", "class", school_class.id,
                           {"student_id": student_id})
        return "", 204

    def upload_roster(self, class_id):
        """US-07: enroll a class from an uploaded CSV. Admins only (route decorator)."""
        school_class, failure = _find_class(class_id)
        if failure:
            return failure

        upload = request.files.get("file")
        if upload is None or not upload.filename:
            return error("Choose a CSV file to upload.", fields={"file": "Choose a CSV file."})
        if not upload.filename.lower().endswith(".csv"):
            return error("Upload a .csv file.", fields={"file": "Upload a .csv file."})
        try:
            # utf-8-sig drops the BOM that Excel puts at the start of a saved CSV.
            text = upload.read().decode("utf-8-sig")
        except UnicodeDecodeError:
            return error("The file must be UTF-8 text.",
                         fields={"file": "The file must be UTF-8 text."})
        try:
            rows = parse_roster(text)
        except RosterError as problem:
            return error(str(problem), fields={"file": str(problem)})

        return jsonify(enroll(school_class, rows, g.user.id))

    def move_student(self, class_id, student_id):
        """Move a student from this class to another in one step (US-29, added 1 Dec)."""
        from_class, failure = _find_class(class_id)
        if failure:
            return failure
        if not from_class.has_student(student_id):
            return error("That student is not in this class.", status=404)

        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return error("Send a JSON object.")
        errors = {}
        to_class_id = _read_user_id(data, "to_class_id", errors)
        if errors:
            return error("Please fix the highlighted fields.", fields=errors)
        if to_class_id == from_class.id:
            message = "Choose a different class."
            return error(message, fields={"to_class_id": message})
        to_class = SchoolClass.find_by_id(to_class_id)
        if to_class is None:
            return error("Class not found.", status=404)

        with get_db().transaction():
            from_class.remove_student(student_id)
            to_class.add_student(student_id)      # no duplicate if already there
            AuditLog.write(g.user.id, "class.student_moved", "class", to_class.id,
                           {"student_id": student_id, "from": from_class.id, "to": to_class.id})

        body = SchoolClass.find_by_id(to_class.id).to_dict()
        body["students"] = to_class.students()
        return jsonify(body)

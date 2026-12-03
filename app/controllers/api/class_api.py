"""JSON endpoints for classes, sections and class membership (US-29).

Admins create and delete classes and choose who is in them. A teacher can see
only the classes they teach ("My Classes"); an admin can see every class.
Every change writes an audit_log row in the same transaction.
"""
import secrets

import pymysql
from flask import g, jsonify, request

from app.controllers.api.helpers import error, parse_number
from app.database import get_db
from app.models.audit_log import AuditLog
from app.models.school_class import SchoolClass
from app.models.user import User
from app.services.roster import CsvError, parse_roster

MAX_NAME = 120
MAX_SECTION = 40
# The browser may send the upload under any of these form field names.
ROSTER_FIELDS = ("file", "roster", "csv")


def _temporary_password():
    """A random password for a freshly imported student.

    Sending it out is a separate job (a reset/notification story); for now the
    account exists with a password nobody knows, which is safer than a shared
    default everyone could guess.
    """
    return secrets.token_urlsafe(16)


def _temporary_password():
    """A random password for a freshly imported student.

    Sending it out is a separate job (a reset/notification story); for now the
    account exists with a password nobody knows, which is safer than a shared
    default everyone could guess.
    """
    return secrets.token_urlsafe(16)
=======
HAS_EXAMS = "This class has exams assigned."
>>>>>>> origin/dev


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
        """US-07: add students to a class from a CSV (name + email columns).

        Existing students are linked to the class, new ones get an account,
        bad rows are skipped and returned to the browser in `errors`.
        """
        school_class, failure = _find_class(class_id)
        if failure:
            return failure
        if not school_class.is_owned_by(g.user):
            return error("You do not have access to this class.", status=403)

        uploaded = next((request.files[field] for field in ROSTER_FIELDS
                         if field in request.files), None)
        if uploaded is None or not uploaded.filename:
            return error("Choose a CSV file to upload.",
                         fields={"file": "This field is required."})
        if not uploaded.filename.lower().endswith(".csv"):
            return error("Only .csv files are accepted.", fields={"file": "Only .csv files."})

        try:
            valid_rows, skipped = parse_roster(uploaded.read())
        except CsvError as exc:
            return error(str(exc), fields={"file": str(exc)})

        added = linked = 0
        for row in valid_rows:
            existing = User.find_by_email(row["email"])
            try:
                if existing is None:
                    student = User.create(row["name"], row["email"],
                                          _temporary_password(), "student")
                    school_class.add_student(student.id)
                    added += 1
                elif existing.role != "student":
                    skipped.append({**row, "reason": "This email belongs to a staff account."})
                elif school_class.has_student(existing.id):
                    skipped.append({**row, "reason": "Already in this class."})
                else:
                    school_class.add_student(existing.id)
                    linked += 1
            except pymysql.err.IntegrityError:
                # The email was inserted between our lookup and this insert.
                skipped.append({**row, "reason": "Could not be saved (duplicate email)."})

        with get_db().transaction():
            AuditLog.write(g.user.id, "class.roster_imported", "class", school_class.id,
                           {"added": added, "linked": linked, "skipped": len(skipped)})

        body = SchoolClass.find_by_id(school_class.id).to_dict()
        body["students"] = school_class.students()
        return jsonify({
            "class": body,
            "students": body["students"],
            "added": added,
            "linked": linked,
            "skipped": len(skipped),
            "total": added + linked + len(skipped),
            "errors": skipped,
        })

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

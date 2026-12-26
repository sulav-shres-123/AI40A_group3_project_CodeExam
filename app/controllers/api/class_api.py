"""JSON endpoints for classes, sections and class membership (US-29).

Admins create and delete classes and choose who is in them. A teacher can see
only the classes they teach ("My Classes"); an admin can see every class.
Every change writes an audit_log row in the same transaction.
Replies, lookups, transactions and the audit row come from BaseController.

Since 17 Dec the person affected gets an email after the commit (app/services/mailer.py):
the teacher of a new class, and a student added to or moved into a class. "email_sent" in the
reply says whether it went out; a failed email never undoes the change.
"""
import pymysql
from flask import current_app, jsonify, request

from app.controllers.api.helpers import parse_number
from app.controllers.base_controller import BaseController
from app.models.school_class import SchoolClass
from app.models.user import User
from app.services import mailer
from app.services.roster import RosterError, enroll, parse_roster

MAX_NAME = 120
MAX_SECTION = 40
HAS_EXAMS = "This class has exams assigned."
HAS_HOMEWORK = "This class has homework assigned."
CLASS_IN_USE = "This class has exams or homework assigned."
CLASS_NOT_FOUND = "Class not found."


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


class ClassApiController(BaseController):
    def list_classes(self):
        if self.is_admin:
            classes = SchoolClass.list_all()
        else:
            classes = SchoolClass.list_for_teacher(self.current_user.id)
        return self.ok([school_class.to_dict() for school_class in classes])

    def get_class(self, class_id):
        school_class, failure = self.find_owned(SchoolClass, class_id, CLASS_NOT_FOUND,
                                                "You do not have access to this class.")
        if failure:
            return failure
        body = school_class.to_dict()
        body["students"] = school_class.students()
        return self.ok(body)

    def create(self):
        data, failure = self.json_body()
        if failure:
            return failure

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
            return self.invalid(errors)

        try:
            with self.transaction():
                school_class = SchoolClass.create(name, section, teacher_id)
                self.audit("class.created", "class", school_class.id,
                           {"name": name, "section": section, "teacher_id": teacher_id})
        except pymysql.err.IntegrityError:
            # Someone else created the same name + section a moment ago.
            return self.error("A class with this name and section already exists.",
                              fields={"section": "Already exists."})
        body = school_class.to_dict()
        body["email_sent"] = mailer.send(mailer.class_added_message(teacher, school_class))
        return self.created(body)

    def delete(self, class_id):
        school_class, failure = self.find_or_404(SchoolClass, class_id, CLASS_NOT_FOUND)
        if failure:
            return failure
        if school_class.has_exams():
            return self.error(HAS_EXAMS, status=409)
        if school_class.has_homework():
            return self.error(HAS_HOMEWORK, status=409)
        try:
            with self.transaction():
                SchoolClass.delete(school_class.id)
                self.audit("class.deleted", "class", school_class.id,
                           {"name": school_class.name, "section": school_class.section})
        except pymysql.err.IntegrityError:
            # An exam or homework was assigned between the check and the delete (RESTRICT).
            return self.error(CLASS_IN_USE, status=409)
        return self.no_content()

    def add_student(self, class_id):
        school_class, failure = self.find_or_404(SchoolClass, class_id, CLASS_NOT_FOUND)
        if failure:
            return failure

        data, failure = self.json_body()
        if failure:
            return failure
        errors = {}
        student_id = _read_user_id(data, "student_id", errors)
        if student_id is not None:
            student = User.find_by_id(student_id)
            if student is None or student.role != "student":
                errors["student_id"] = "Must be a student."
        if errors:
            return self.invalid(errors)

        with self.transaction():
            added = school_class.add_student(student_id)     # False if already in the class
            if added:
                self.audit("class.student_added", "class", school_class.id,
                           {"student_id": student_id})

        body = SchoolClass.find_by_id(school_class.id).to_dict()
        body["students"] = school_class.students()
        # Only a real change is announced: adding someone twice sends nothing.
        body["email_sent"] = (mailer.send(mailer.class_added_message(student, school_class))
                              if added else False)
        return self.ok(body)

    def remove_student(self, class_id, student_id):
        school_class, failure = self.find_or_404(SchoolClass, class_id, CLASS_NOT_FOUND)
        if failure:
            return failure
        if not school_class.has_student(student_id):
            return self.error("That student is not in this class.", status=404)
        with self.transaction():
            school_class.remove_student(student_id)
            self.audit("class.student_removed", "class", school_class.id,
                       {"student_id": student_id})
        return self.no_content()

    def upload_roster(self, class_id):
        """US-07: enroll a class from an uploaded CSV. Admins only (route decorator)."""
        school_class, failure = self.find_or_404(SchoolClass, class_id, CLASS_NOT_FOUND)
        if failure:
            return failure

        upload = request.files.get("file")
        if upload is None or not upload.filename:
            return self.error("Choose a CSV file to upload.",
                              fields={"file": "Choose a CSV file."})
        if not upload.filename.lower().endswith(".csv"):
            return self.error("Upload a .csv file.", fields={"file": "Upload a .csv file."})
        # MAX_CONTENT_LENGTH is larger for profile photos; the roster keeps its own 1 MB cap.
        raw = upload.read(current_app.config["ROSTER_MAX_BYTES"] + 1)
        if len(raw) > current_app.config["ROSTER_MAX_BYTES"]:
            return jsonify(error="too_large", message="Upload a file smaller than 1 MB."), 413
        try:
            # utf-8-sig drops the BOM that Excel puts at the start of a saved CSV.
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            return self.error("The file must be UTF-8 text.",
                              fields={"file": "The file must be UTF-8 text."})
        try:
            rows = parse_roster(text)
        except RosterError as problem:
            return self.error(str(problem), fields={"file": str(problem)})

        return self.ok(enroll(school_class, rows, self.current_user.id))

    def move_student(self, class_id, student_id):
        """Move a student from this class to another in one step (US-29, added 1 Dec)."""
        from_class, failure = self.find_or_404(SchoolClass, class_id, CLASS_NOT_FOUND)
        if failure:
            return failure
        if not from_class.has_student(student_id):
            return self.error("That student is not in this class.", status=404)

        data, failure = self.json_body()
        if failure:
            return failure
        errors = {}
        to_class_id = _read_user_id(data, "to_class_id", errors)
        if errors:
            return self.invalid(errors)
        if to_class_id == from_class.id:
            message = "Choose a different class."
            return self.error(message, fields={"to_class_id": message})
        to_class, failure = self.find_or_404(SchoolClass, to_class_id, CLASS_NOT_FOUND)
        if failure:
            return failure

        with self.transaction():
            from_class.remove_student(student_id)
            added = to_class.add_student(student_id)      # no duplicate if already there
            self.audit("class.student_moved", "class", to_class.id,
                       {"student_id": student_id, "from": from_class.id, "to": to_class.id})

        body = SchoolClass.find_by_id(to_class.id).to_dict()
        body["students"] = to_class.students()
        student = User.find_by_id(student_id)
        body["email_sent"] = (mailer.send(mailer.class_added_message(student, to_class))
                              if added and student else False)
        return self.ok(body)

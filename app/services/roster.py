"""Class rosters from CSV (US-07).

Parsing and enrolling live here because a roster touches users and class_students:
an existing student is only linked, a new email gets an account with a temporary
password. Everything happens in one transaction, so a failure saves nothing.
"""
import csv
import io
import re

from app.database import get_db
from app.models.audit_log import AuditLog
from app.models.user import User

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
REQUIRED_COLUMNS = ("name", "email")


class RosterError(ValueError):
    """The file can't be used as a roster at all (missing columns, broken CSV)."""


def parse_roster(text):
    """CSV text -> list of {"row", "name", "email"} dicts; the header line is row 1.

    Header names are matched case-insensitively with surrounding spaces trimmed.
    Unknown columns are ignored.
    """
    try:
        reader = csv.DictReader(io.StringIO(text))
        headers = {(header or "").strip().lower() for header in (reader.fieldnames or [])}
        if not set(REQUIRED_COLUMNS) <= headers:
            raise RosterError("The CSV needs a name column and an email column.")
        rows = []
        for raw in reader:
            values = {(key or "").strip().lower(): (value or "")
                      for key, value in raw.items() if key is not None}
            rows.append({
                "row": reader.line_num,
                "name": values.get("name", "").strip(),
                "email": values.get("email", "").strip().lower(),
            })
        return rows
    except csv.Error as exc:
        raise RosterError("That file isn't valid CSV.") from exc


def enroll(school_class, rows, actor_id):
    """Create or link every parsed row, then write one audit row. Returns the response body.

    A skipped row never stops the upload: its reason goes into "errors" and the other
    rows still count. The temporary password of a new account appears only here.
    """
    added = linked = 0
    errors = []
    new_accounts = []
    seen = set()
    with get_db().transaction():
        for row in rows:
            name, email = row["name"], row["email"]
            if not name or not email:
                errors.append(_skip(row, "Missing name or email"))
                continue
            if not EMAIL_PATTERN.match(email):
                errors.append(_skip(row, "Invalid email"))
                continue
            if email in seen:
                errors.append(_skip(row, "Duplicate in file"))
                continue
            seen.add(email)

            existing = User.find_by_email(email)
            if existing is not None and existing.role != "student":
                errors.append(_skip(row, "Not a student account"))
                continue
            if existing is not None:
                school_class.add_student(existing.id)      # no-op if already in the class
                linked += 1
            else:
                student, temporary_password = User.create_with_temporary_password(
                    name, email, "student")
                school_class.add_student(student.id)
                new_accounts.append({"name": name, "email": email,
                                     "temporary_password": temporary_password})
                added += 1

        AuditLog.write(actor_id, "class.roster_uploaded", "class", school_class.id,
                       {"added": added, "linked": linked, "skipped": len(errors)})

    return {"added": added, "linked": linked, "skipped": len(errors),
            "errors": errors, "new_accounts": new_accounts}


def _skip(row, reason):
    return {"row": row["row"], "email": row["email"], "reason": reason}

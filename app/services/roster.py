"""Parse a class-roster CSV for US-07 (teacher uploads a roster).

This module is pure parsing: it never touches the database. The controller
(app.controllers.api.class_api.upload_roster) does the creating/linking, which
keeps the rules here easy to unit-test.

Accepted format: a header row with at least `name` and `email` columns
(case-insensitive; extra columns such as id/section are ignored). Every row
needs a non-empty name and a valid email. Bad rows are collected in `skipped`
with a human-readable reason instead of aborting the whole file.
"""
import csv
import io
import re

MAX_BYTES = 1_000_000        # 1 MB is plenty for a class roster
MAX_ROWS = 2000
MAX_NAME = 120
MAX_EMAIL = 255

# Deliberately simple: one @, no spaces, a dot in the domain. Good enough to
# catch typos; the users table's UNIQUE(email) is the real guard against dupes.
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class CsvError(ValueError):
    """The whole file is unusable (too big, wrong encoding, missing columns)."""


def parse_roster(raw):
    """Return (rows, skipped) for one uploaded CSV.

    rows    -> [{"row": int, "name": str, "email": str}] for valid rows
    skipped -> [{"row": int, "name": str, "email": str, "reason": str}]

    Row numbers are 1-based and include the header, so they match what the
    person sees in a spreadsheet.
    """
    if isinstance(raw, str):
        raw = raw.encode("utf-8")
    if raw is None:
        raise CsvError("No file received.")
    if len(raw) > MAX_BYTES:
        raise CsvError("The file is larger than 1 MB.")
    try:
        text = raw.decode("utf-8-sig")     # utf-8-sig also strips a stray BOM
    except UnicodeDecodeError:
        raise CsvError("The file must be UTF-8 text.")

    reader = csv.DictReader(io.StringIO(text))
    headers = [(header or "").strip().lower() for header in (reader.fieldnames or [])]
    if "name" not in headers or "email" not in headers:
        raise CsvError("The CSV must have 'name' and 'email' columns.")

    rows, skipped = [], []
    seen = {}
    for index, record in enumerate(reader, start=2):
        # Header casing is preserved by DictReader, so normalise the keys here.
        data = {}
        for key, value in record.items():
            if key is None:                 # extra cells beyond the header row
                continue
            data[key.strip().lower()] = (value or "").strip()

        name = data.get("name", "")
        email = data.get("email", "").lower()
        reason = _row_error(name, email)
        if reason:
            skipped.append({"row": index, "name": name, "email": email, "reason": reason})
            continue
        if email in seen:
            skipped.append({"row": index, "name": name, "email": email,
                            "reason": f"Duplicate of row {seen[email]} in this file."})
            continue
        seen[email] = index
        rows.append({"row": index, "name": name, "email": email})
        if len(rows) > MAX_ROWS:
            raise CsvError(f"The roster has more than {MAX_ROWS} students.")

    return rows, skipped


def _row_error(name, email):
    """Return a reason string for an unusable row, or '' when the row is fine."""
    if not name:
        return "Missing name."
    if len(name) > MAX_NAME:
        return f"Name is longer than {MAX_NAME} characters."
    if not email:
        return "Missing email."
    if len(email) > MAX_EMAIL:
        return f"Email is longer than {MAX_EMAIL} characters."
    if not _EMAIL_RE.match(email):
        return "Invalid email address."
    return ""

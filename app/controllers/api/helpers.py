"""JSON helpers shared by the /api controllers."""
from datetime import datetime, timezone

from flask import jsonify


def error(message, status=400, fields=None):
    body = {"error": "validation", "message": message}
    if fields:
        body["fields"] = fields
    return jsonify(body), status


def parse_datetime(value, field):
    """Accept an ISO-8601 string; return (utc_naive_datetime, error_message)."""
    if value in (None, ""):
        return None, None
    if not isinstance(value, str):
        return None, f"{field} must be an ISO-8601 date-time string."
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None, f"{field} must be an ISO-8601 date-time string."
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed, None


def parse_number(value, field, *, integer=False, minimum=None, maximum=None):
    """Return (number, error_message). Rejects bools and non-numeric strings."""
    if isinstance(value, bool) or value is None:
        return None, f"{field} must be a number."
    try:
        number = int(value) if integer else float(value)
    except (TypeError, ValueError):
        return None, f"{field} must be a {'whole ' if integer else ''}number."
    if integer and isinstance(value, float) and not value.is_integer():
        return None, f"{field} must be a whole number."
    if minimum is not None and number < minimum:
        return None, f"{field} must be at least {minimum}."
    if maximum is not None and number > maximum:
        return None, f"{field} must be at most {maximum}."
    return number, None

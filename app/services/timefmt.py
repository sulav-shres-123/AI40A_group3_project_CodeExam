"""Showing server times in pages.

Every time in the database is UTC (app/services/clock.py). The local_time filter writes it
as "2026-12-22 03:46 UTC" inside a <time> tag. static/js/local_time.js then rewrites the
text in the viewer's own time zone, so every page shows the same local time as the
dashboards; without JavaScript the UTC text stays and is still labelled.
"""
from datetime import datetime

from markupsafe import Markup, escape


def local_time(value):
    """Jinja filter: {{ submission.submitted_at|local_time }}."""
    if value is None or value == "":
        return ""
    if not isinstance(value, datetime):
        return escape(str(value))
    iso = value.replace(microsecond=0).isoformat() + "Z"
    text = value.strftime("%Y-%m-%d %H:%M") + " UTC"
    return Markup('<time class="local-time" datetime="{}">{}</time>').format(iso, text)

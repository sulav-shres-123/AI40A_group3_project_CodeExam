"""Read-only personal-data export and controlled erasure requests."""
import json
from decimal import Decimal

from flask import Response

from app.database import get_db


class PersonalDataExport:
    def __init__(self, user):
        self.user = user
        self.db = get_db()

    def build(self):
        uid = self.user.id
        account = self.db.fetch_one(
            "SELECT id, name, email, role, active, must_change_password, profile_photo, "
            "privacy_acknowledged_at, privacy_notice_version FROM users WHERE id = %s", (uid,))
        return {
            "schema_version": "1.0",
            "export_notice": "Password hashes and unrelated users are excluded. This export may contain code entered by the account.",
            "account": self._json_types(account),
            "class_memberships": self._rows("SELECT c.id, c.name, c.section, c.created_at "
                "FROM class_students cs JOIN classes c ON c.id=cs.class_id "
                "WHERE cs.student_id=%s", (uid,)),
            "exam_sessions": self._rows("SELECT id, exam_id, started_at, deadline_at, time_multiplier, "
                "extra_minutes, status, submitted_at FROM exam_sessions WHERE student_id=%s", (uid,)),
            "submissions": self._rows("SELECT s.id, s.session_id, s.question_id, s.code, s.submitted_at, "
                "s.is_final, s.status, s.auto_score, s.tests_passed, s.tests_total, s.attempts, "
                "s.graded_at FROM submissions s JOIN exam_sessions e ON e.id=s.session_id "
                "WHERE e.student_id=%s", (uid,)),
            "code_snapshots": self._rows("SELECT cs.id, cs.session_id, cs.question_id, cs.code, cs.saved_at "
                "FROM code_snapshots cs JOIN exam_sessions e ON e.id=cs.session_id "
                "WHERE e.student_id=%s", (uid,)),
            "accommodations": self._rows("SELECT exam_id, time_multiplier, extra_minutes, updated_at "
                "FROM exam_accommodations WHERE student_id=%s", (uid,)),
            "integrity_events": self._rows("SELECT ie.id, ie.session_id, ie.event_type, ie.occurred_at, ie.detail "
                "FROM integrity_events ie JOIN exam_sessions e ON e.id=ie.session_id "
                "WHERE e.student_id=%s", (uid,)),
            "practice_attempts": self._rows("SELECT id, question_id, code, status, tests_passed, tests_total, "
                "attempted_at, homework_id, is_late FROM practice_attempts WHERE student_id=%s", (uid,)),
            "homework_snapshots": self._rows("SELECT homework_id, question_id, code, saved_at "
                "FROM homework_snapshots WHERE student_id=%s", (uid,)),
            "ai_hints": self._rows("SELECT id, question_id, homework_id, code_hash, code_lines, hint, created_at "
                "FROM ai_hints WHERE student_id=%s", (uid,)),
            "discussion_posts": self._rows("SELECT id, class_id, question_id, parent_id, body, created_at, edited_at "
                "FROM discussion_posts WHERE author_id=%s", (uid,)),
            "questions_authored": self._rows("SELECT id, title, topic, statement, source, moderation_status, "
                "rejection_reason, approved_at FROM questions WHERE author_id=%s", (uid,)),
            "audit_entries": self._rows("SELECT id, action, target_type, target_id, details, created_at "
                "FROM audit_log WHERE actor_id=%s", (uid,)),
        }

    def _rows(self, sql, params):
        return [self._json_types(row) for row in self.db.fetch_all(sql, params)]

    @staticmethod
    def _json_types(value):
        if isinstance(value, dict):
            return {key: PersonalDataExport._json_types(item) for key, item in value.items()}
        if isinstance(value, list):
            return [PersonalDataExport._json_types(item) for item in value]
        if isinstance(value, Decimal):
            return float(value)
        if hasattr(value, "isoformat"):
            return value.isoformat()
        return value


def personal_data_json_response(user):
    data = PersonalDataExport(user).build()
    body = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    response = Response(body, mimetype="application/json")
    response.headers["Content-Disposition"] = (f'attachment; filename="codeexam-data-{user.id}.json"')
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response

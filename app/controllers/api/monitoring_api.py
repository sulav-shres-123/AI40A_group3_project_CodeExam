"""Live monitoring API (US-27): progress and integrity signals for one exam.

The teacher who owns the exam and any admin may open the monitor. Students post their own
integrity events here while their session is active; the server sets the timestamp.
"""
from app.controllers.base_controller import BaseController
from app.models.code_snapshot import CodeSnapshot
from app.models.exam import Exam
from app.models.exam_session import ExamSession
from app.models.integrity_event import IntegrityEvent
from app.models.submission import Submission
from app.services import clock

EXAM_NOT_FOUND = "Exam not found."
NOT_YOUR_EXAM = "You do not have access to this exam."
POLL_SECONDS = 5
MAX_DETAIL = 255


class MonitoringApiController(BaseController):
    def exam_monitor(self, exam_id):
        """Every assigned student with session status, progress, time left and flags."""
        exam, failure = self.find_owned(Exam, exam_id, EXAM_NOT_FOUND, NOT_YOUR_EXAM)
        if failure:
            return failure

        now = clock.now()
        question_count, _ = exam.question_summary()
        submitted = Submission.count_submitted_for_exam(exam.id)
        saved = CodeSnapshot.count_saved_for_exam(exam.id)
        flags = IntegrityEvent.counts_for_exam(exam.id)
        students = []
        for row in ExamSession.list_students_for_exam(exam.id):
            session_id = row["session_id"]
            status = row["status"] or "not_started"
            deadline = row["deadline_at"]
            if status == "active" and (deadline is None or now >= deadline):
                status = "expired"
            active = status == "active"
            by_type = flags.get(session_id, {}) if session_id is not None else {}
            students.append({
                "student_id": row["student_id"],
                "name": row["name"],
                "email": row["email"],
                "session_id": session_id,
                "status": status,
                "started_at": ExamSession.iso(row["started_at"]),
                "deadline_at": ExamSession.iso(deadline),
                "seconds_left": (max(0, int((deadline - now).total_seconds()))
                                 if active else 0),
                "questions_submitted": (submitted.get(session_id, 0)
                                        if session_id is not None else 0),
                "questions_total": question_count,
                # Mid-exam nothing is submitted yet (one submit at the end), so the monitor
                # shows how many answers have saved code instead.
                "questions_saved": (saved.get(session_id, 0)
                                    if session_id is not None else 0),
                "flag_count": sum(by_type.values()),
                "flags_by_type": by_type,
            })

        return self.ok({
            "exam": {
                "id": exam.id,
                "title": exam.title,
                "status": exam.status,
                "opens_at": ExamSession.iso(exam.opens_at),
                "closes_at": ExamSession.iso(exam.closes_at),
                "question_count": question_count,
            },
            "server_now": ExamSession.iso(now),
            "poll_seconds": POLL_SECONDS,
            "students": students,
            "recent_events": [{
                "id": row["id"],
                "student_name": row["student_name"],
                "event_type": row["event_type"],
                "occurred_at": ExamSession.iso(row["occurred_at"]),
            } for row in IntegrityEvent.recent_for_exam(exam.id)],
        })

    def record_event(self, session_id):
        """Log one integrity signal for the student's own active session (US-27)."""
        session, failure = self.active_session(session_id)
        if failure:
            return failure

        data, failure = self.json_body()
        if failure:
            return failure
        event_type = data.get("event_type")
        if event_type not in IntegrityEvent.EVENT_TYPES:
            message = "event_type must be one of: " + ", ".join(IntegrityEvent.EVENT_TYPES) + "."
            return self.invalid({"event_type": message})
        detail = data.get("detail")
        if detail is not None:
            if not isinstance(detail, str):
                return self.invalid({"detail": "detail must be text."})
            detail = detail.strip() or None
            if detail is not None and len(detail) > MAX_DETAIL:
                return self.invalid({"detail": f"detail must be {MAX_DETAIL} characters or fewer."})

        event = IntegrityEvent.create(session.id, event_type, detail)
        return self.created(event.to_dict())

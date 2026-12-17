"""Teacher endpoints for exam sessions: per-student time extensions (US-09).

An extension is a time multiplier and/or extra minutes stored on the student's session.
The server recalculates the deadline from started_at, the exam duration and the exam
close time; nothing time-related is accepted from the browser. Every extension writes
one audit_log row with the teacher as actor, in the same transaction as the update.
"""
from app.controllers.api.helpers import parse_number
from app.controllers.base_controller import BaseController
from app.models.exam import Exam
from app.models.exam_session import ExamSession
from app.services import clock
from app.services.sessions import compute_deadline, seconds_left

SESSION_NOT_FOUND = "Session not found."
EXAM_NOT_FOUND = "Exam not found."
NOT_YOUR_SESSION = "You do not have access to this session."
NOT_YOUR_EXAM = "You do not have access to this exam."
SESSION_ENDED = "This exam session has ended."
MAX_MULTIPLIER = 10
MAX_EXTRA_MINUTES = 1440
iso = ExamSession.iso


class SessionApiController(BaseController):
    def list_for_exam(self, exam_id):
        """Students in this exam's classes with their session state and extensions (US-09).

        The teacher's extension panel needs each student's session_id before it can call
        extend(); students who have not started have session_id=None and can_extend=False.
        """
        exam, failure = self.find_owned(Exam, exam_id, EXAM_NOT_FOUND, NOT_YOUR_EXAM)
        if failure:
            return failure

        now = clock.now()
        students = []
        for row in ExamSession.list_students_for_exam(exam.id):
            deadline = row["deadline_at"]
            can_extend = (row["session_id"] is not None and row["status"] == "active"
                          and deadline is not None and now < deadline)
            students.append({
                "student_id": row["student_id"],
                "name": row["name"],
                "email": row["email"],
                "session_id": row["session_id"],
                "status": row["status"] or "not_started",
                "started_at": iso(row["started_at"]),
                "deadline_at": iso(deadline),
                "time_multiplier": (float(row["time_multiplier"])
                                    if row["time_multiplier"] is not None else 1.0),
                "extra_minutes": (int(row["extra_minutes"])
                                  if row["extra_minutes"] is not None else 0),
                "seconds_left": (max(0, int((deadline - now).total_seconds()))
                                 if can_extend else 0),
                "can_extend": can_extend,
            })
        return self.ok({"exam": exam.to_dict(), "server_now": iso(now), "students": students})

    def extend(self, session_id):
        """Grant this student extra time (US-09): a 1.5x multiplier or extra minutes."""
        session = ExamSession.find_by_id(session_id)
        if session is None:
            return self.error(SESSION_NOT_FOUND, status=404)
        exam = Exam.find_by_id(session.exam_id)
        if exam is None or not exam.is_owned_by(self.current_user):
            return self.error(NOT_YOUR_SESSION, status=403)

        data, failure = self.json_body()
        if failure:
            return failure
        if "time_multiplier" not in data and "extra_minutes" not in data:
            message = "Send a time_multiplier or extra_minutes."
            return self.error(message, fields={"time_multiplier": message,
                                               "extra_minutes": message})

        errors = {}
        multiplier = float(session.time_multiplier)
        if "time_multiplier" in data:
            value, message = parse_number(data.get("time_multiplier"), "time_multiplier",
                                          minimum=1, maximum=MAX_MULTIPLIER)
            if message:
                errors["time_multiplier"] = message
            else:
                multiplier = round(value, 2)   # time_multiplier is DECIMAL(4, 2)
        extra_minutes = int(session.extra_minutes or 0)
        if "extra_minutes" in data:
            value, message = parse_number(data.get("extra_minutes"), "extra_minutes",
                                          integer=True, minimum=0,
                                          maximum=MAX_EXTRA_MINUTES)
            if message:
                errors["extra_minutes"] = message
            else:
                extra_minutes = value
        if errors:
            return self.invalid(errors)

        now = clock.now()
        if session.status != "active" or now >= session.deadline_at:
            return self.error(SESSION_ENDED, status=409)

        old_deadline = session.deadline_at
        new_deadline = compute_deadline(session.started_at, exam.duration_minutes,
                                        multiplier, extra_minutes, exam.closes_at)
        with self.transaction():
            session = session.save(deadline_at=new_deadline, time_multiplier=multiplier,
                                   extra_minutes=extra_minutes)
            self.audit("session.extension_granted", "session", session.id, {
                "exam_id": exam.id,
                "student_id": session.student_id,
                "time_multiplier": float(session.time_multiplier),
                "extra_minutes": int(session.extra_minutes),
                "old_deadline_at": iso(old_deadline),
                "new_deadline_at": iso(session.deadline_at),
            })

        body = session.to_dict()
        body.update(
            time_multiplier=float(session.time_multiplier),
            extra_minutes=int(session.extra_minutes),
            server_now=iso(now),
            seconds_left=seconds_left(session, now),
        )
        return self.ok(body)

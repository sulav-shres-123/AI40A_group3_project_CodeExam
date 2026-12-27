"""Teacher endpoints for exam sessions: per-student time extensions (US-09).

An extension is a time multiplier and/or extra minutes stored on the student's session.
The server recalculates the deadline from started_at, the exam duration and the exam
close time; nothing time-related is accepted from the browser. Every extension writes
one audit_log row with the teacher as actor, in the same transaction as the update.
"""
from app.controllers.api.helpers import parse_number
from app.controllers.base_controller import BaseController
from app.models.exam import Exam
from app.models.exam_accommodation import ExamAccommodation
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


def _read_extension(data, multiplier, extra_minutes):
    """Validate time_multiplier / extra_minutes from a JSON body.
    Returns (multiplier, extra_minutes, errors); missing values keep the given defaults."""
    if "time_multiplier" not in data and "extra_minutes" not in data:
        return multiplier, extra_minutes, {"_body": "Send a time_multiplier or extra_minutes."}
    errors = {}
    if "time_multiplier" in data:
        value, message = parse_number(data.get("time_multiplier"), "time_multiplier",
                                      minimum=1, maximum=MAX_MULTIPLIER)
        if message:
            errors["time_multiplier"] = message
        else:
            multiplier = round(value, 2)   # time_multiplier is DECIMAL(4, 2)
    if "extra_minutes" in data:
        value, message = parse_number(data.get("extra_minutes"), "extra_minutes",
                                      integer=True, minimum=0, maximum=MAX_EXTRA_MINUTES)
        if message:
            errors["extra_minutes"] = message
        else:
            extra_minutes = value
    return multiplier, extra_minutes, errors


class SessionApiController(BaseController):
    def _extension_errors(self, errors):
        if "_body" in errors:
            message = errors["_body"]
            return self.error(message, fields={"time_multiplier": message,
                                               "extra_minutes": message})
        return self.invalid(errors)

    def list_for_exam(self, exam_id):
        """Students in this exam's classes with their session state and extensions (US-09).

        The teacher's extension panel needs each student's session_id before it can call
        extend(); students who have not started have session_id=None and can_extend=False,
        but can_plan=True: extra time set for them now applies when they press Start.
        """
        exam, failure = self.find_owned(Exam, exam_id, EXAM_NOT_FOUND, NOT_YOUR_EXAM)
        if failure:
            return failure

        now = clock.now()
        planned = ExamAccommodation.for_exam(exam.id)
        window_open = exam.closes_at is None or now < exam.closes_at
        students = []
        for row in ExamSession.list_students_for_exam(exam.id):
            deadline = row["deadline_at"]
            can_extend = (row["session_id"] is not None and row["status"] == "active"
                          and deadline is not None and now < deadline)
            plan = planned.get(row["student_id"]) if row["session_id"] is None else None
            if plan is not None:
                row = dict(row, time_multiplier=plan.time_multiplier,
                           extra_minutes=plan.extra_minutes)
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
                "can_plan": row["session_id"] is None and window_open,
            })
        return self.ok({"exam": exam.to_dict(), "server_now": iso(now), "students": students})

    def plan(self, exam_id, student_id):
        """Set a student's extra time before they start the exam (US-09 accommodation)."""
        exam, failure = self.find_owned(Exam, exam_id, EXAM_NOT_FOUND, NOT_YOUR_EXAM)
        if failure:
            return failure
        if not exam.is_assigned_to_student(student_id):
            return self.error("This student isn't in a class assigned to this exam.",
                              status=404)
        if ExamSession.find_for(exam.id, student_id) is not None:
            return self.error("This student has already started. Add time to their session "
                              "instead.", status=409)

        data, failure = self.json_body()
        if failure:
            return failure
        multiplier, extra_minutes, errors = _read_extension(data, 1.0, 0)
        if errors:
            return self._extension_errors(errors)

        with self.transaction():
            plan = ExamAccommodation.set_for(exam.id, student_id, multiplier, extra_minutes)
            self.audit("exam.extra_time_planned", "exam", exam.id, {
                "student_id": student_id,
                "time_multiplier": float(plan.time_multiplier),
                "extra_minutes": int(plan.extra_minutes),
            })
        return self.ok(plan.to_dict())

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
        multiplier, extra_minutes, errors = _read_extension(
            data, float(session.time_multiplier), int(session.extra_minutes or 0))
        if errors:
            return self._extension_errors(errors)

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

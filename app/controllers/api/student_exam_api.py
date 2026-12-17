"""JSON endpoints for students: my exams, exam instructions, starting an exam and reading
my session (US-12).

Times come only from the server clock (clock.now()). Any time sent in a request body is
ignored. No question content is returned here: US-13 serves questions.
"""
from app.controllers.base_controller import BaseController
from app.models.base_model import BaseModel
from app.models.exam import Exam
from app.models.exam_session import ExamSession
from app.services import clock
from app.services.auto_submit import finalise_expired
from app.services.exam_access import check_student_access
from app.services.sessions import SessionRefused, exam_state, seconds_left, start_session

# What the exam screen watches (best effort, NFR-06). Shown to the student before they start.
MONITORED = ["tab switches", "full-screen exits", "paste attempts"]

iso = BaseModel.iso        # one date format for the whole app, defined in the parent model


def instructions_for(exam, student_id):
    """The instructions data, shared by the API and the plain instructions page."""
    question_count, total_points = exam.question_summary()
    session = ExamSession.find_for(exam.id, student_id)
    return {
        "title": exam.title,
        "duration_minutes": exam.duration_minutes,
        "question_count": question_count,
        "total_points": total_points,
        "opens_at": iso(exam.opens_at),
        "closes_at": iso(exam.closes_at),
        "monitored": list(MONITORED),
        "state": exam_state(exam, session, clock.now()),
    }


def _session_body(session, now):
    return {
        "session_id": session.id,
        "started_at": iso(session.started_at),
        "deadline_at": iso(session.deadline_at),
        "server_now": iso(now),
        "seconds_left": seconds_left(session, now),
    }


class StudentExamApiController(BaseController):
    def list_exams(self):
        """Published exams assigned to my classes. Viewing this list never starts an exam.

        A session of mine whose time ran out is finished first (US-19), so it shows as
        submitted even if the worker hasn't swept it yet.
        """
        student_id = self.current_user.id
        finalise_expired(student_id)
        now = clock.now()
        items = []
        for exam in Exam.list_published_for_student(student_id):
            check_student_access(exam, student_id)
            question_count, total_points = exam.question_summary()
            session = ExamSession.find_for(exam.id, student_id)
            items.append({
                "id": exam.id,
                "title": exam.title,
                "duration_minutes": exam.duration_minutes,
                "opens_at": iso(exam.opens_at),
                "closes_at": iso(exam.closes_at),
                "question_count": question_count,
                "total_points": total_points,
                "state": exam_state(exam, session, now),
                "session_id": session.id if session else None,
            })
        return self.ok(items)

    def instructions(self, exam_id):
        """Instructions only: never creates a session, never returns question content."""
        exam = check_student_access(Exam.find_by_id(exam_id), self.current_user.id)
        return self.ok(instructions_for(exam, self.current_user.id))

    def start(self, exam_id):
        """Start my session, or resume it if it is already active (US-17).

        The request body is ignored on purpose. A new session answers 201; reopening an
        exam with an active session answers 200 with the same session_id and deadline.
        """
        exam = check_student_access(Exam.find_by_id(exam_id), self.current_user.id)
        try:
            session, created = start_session(exam, self.current_user.id)
        except SessionRefused as refused:
            return self.error(refused.message, status=refused.status)
        body = _session_body(session, clock.now())
        return self.created(body) if created else self.ok(body)

    def get_session(self, session_id):
        """My own session, with the server time so the countdown (US-19) can correct
        for a wrong client clock. find_owned gives 404, or 403 for anyone else's session:
        ExamSession does not let admins in (ADMIN_OWNS_ALL = False)."""
        session, failure = self.find_owned(ExamSession, session_id, "Session not found.",
                                           "This isn't your session.")
        if failure:
            return failure
        now = clock.now()
        body = session.to_dict()
        body.update(server_now=iso(now), seconds_left=seconds_left(session, now))
        return self.ok(body)

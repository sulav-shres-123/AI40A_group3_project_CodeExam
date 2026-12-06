"""JSON endpoints for students: my exams, exam instructions, starting an exam and reading
my session (US-12).

Times come only from the server clock (clock.now()). Any time sent in a request body is
ignored. No question content is returned here: US-13 serves questions.
"""
from flask import g, jsonify

from app.controllers.api.helpers import error
from app.models.exam import Exam
from app.models.exam_session import ExamSession
from app.services import clock
from app.services.exam_access import check_student_access
from app.services.sessions import SessionRefused, exam_state, seconds_left, start_session

# What the exam screen watches (best effort, NFR-06). Shown to the student before they start.
MONITORED = ["tab switches", "full-screen exits", "paste attempts"]


def _iso(value):
    return value.isoformat() if value is not None else None


def instructions_for(exam, student_id):
    """The instructions data, shared by the API and the plain instructions page."""
    question_count, total_points = exam.question_summary()
    session = ExamSession.find_for(exam.id, student_id)
    return {
        "title": exam.title,
        "duration_minutes": exam.duration_minutes,
        "question_count": question_count,
        "total_points": total_points,
        "opens_at": _iso(exam.opens_at),
        "closes_at": _iso(exam.closes_at),
        "monitored": list(MONITORED),
        "state": exam_state(exam, session, clock.now()),
    }


def _session_body(session, now):
    return {
        "session_id": session.id,
        "started_at": _iso(session.started_at),
        "deadline_at": _iso(session.deadline_at),
        "server_now": _iso(now),
        "seconds_left": seconds_left(session, now),
    }


class StudentExamApiController:
    def list_exams(self):
        """Published exams assigned to my classes. Viewing this list creates nothing."""
        now = clock.now()
        items = []
        for exam in Exam.list_published_for_student(g.user.id):
            check_student_access(exam, g.user.id)
            question_count, total_points = exam.question_summary()
            session = ExamSession.find_for(exam.id, g.user.id)
            items.append({
                "id": exam.id,
                "title": exam.title,
                "duration_minutes": exam.duration_minutes,
                "opens_at": _iso(exam.opens_at),
                "closes_at": _iso(exam.closes_at),
                "question_count": question_count,
                "total_points": total_points,
                "state": exam_state(exam, session, now),
                "session_id": session.id if session else None,
            })
        return jsonify(items)

    def instructions(self, exam_id):
        """Instructions only: never creates a session, never returns question content."""
        exam = check_student_access(Exam.find_by_id(exam_id), g.user.id)
        return jsonify(instructions_for(exam, g.user.id))

    def start(self, exam_id):
        """Start my session. The request body is ignored on purpose.

        A second start for the same exam is refused (US-12); the student resumes from
        the dashboard, which links straight to the running session.
        """
        exam = check_student_access(Exam.find_by_id(exam_id), g.user.id)
        try:
            session, _ = start_session(exam, g.user.id)
        except SessionRefused as refused:
            return error(refused.message, status=refused.status)
        response = jsonify(_session_body(session, clock.now()))
        response.status_code = 201
        return response

    def get_session(self, session_id):
        """My own session, with the server time so the countdown (US-19) can correct
        for a wrong client clock."""
        session = ExamSession.find_by_id(session_id)
        if session is None:
            return error("Session not found.", status=404)
        if not session.is_owned_by(g.user):
            return error("This isn't your session.", status=403)
        now = clock.now()
        body = session.to_dict()
        body.update(server_now=_iso(now), seconds_left=seconds_left(session, now))
        return jsonify(body)

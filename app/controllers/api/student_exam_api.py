"""JSON endpoints for students: my exams, exam instructions, starting an exam and reading
my session (US-12).

Times come only from the server clock (clock.now()). Any time sent in a request body is
ignored. No question content is returned here: US-13 serves questions.
"""
from app.controllers.base_controller import BaseController
from app.models.base_model import BaseModel
from app.models.code_snapshot import CodeSnapshot
from app.models.exam import Exam
from app.models.exam_session import ExamSession
from app.models.question import Question
from app.models.submission import Submission
from app.services import clock
from app.services.auto_submit import finalise_expired
from app.services.dashboard_data import session_score
from app.services.exam_access import check_student_access
from app.services.sessions import (SessionRefused, exam_state, question_status,
                                   seconds_left, start_session)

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
        "instructions": exam.instructions or "",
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


def _resume_question(session, number, question):
    """One question with the code the student should get back when the workspace reopens.

    Only Question.to_student_dict() is used, so hidden tests never leave the server. The
    saved code is the final submission when there is one, else the newest auto-save.
    """
    body = question.to_student_dict()
    body["number"] = number
    body["status"] = question_status(session, question)
    body["cpu_limit"] = float(question.cpu_limit)
    body["memory_limit"] = question.memory_limit

    submission = Submission.find_final_for(session.id, question.id)
    if submission is not None:
        body["saved_code"] = submission.code
        body["saved_at"] = Submission.iso(submission.submitted_at)
        body["submission"] = submission.to_progress_dict()
        return body

    latest = CodeSnapshot.latest_for(session.id, question.id)
    body["saved_code"] = latest.code if latest else None
    body["saved_at"] = latest.iso(latest.saved_at) if latest else None
    body["submission"] = None
    return body


class StudentExamApiController(BaseController):
    def list_exams(self):
        """Published exams assigned to my classes. Viewing this list never starts an exam.

        A session of mine whose time ran out is finished first (US-19), so it shows as
        submitted even if the worker hasn't swept it yet.
        """
        student_id = self.current_user.id
        finalise_expired(student_id)
        now = clock.now()
        classes_by_exam = Exam.classes_for_student(student_id)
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
                "classes": classes_by_exam.get(exam.id, []),
            })
            # Read-only extras for the exam list: time left on an attempt in progress, and the
            # score of a submitted one (None while answers are still being graded).
            state = items[-1]["state"]
            if session is not None and state == "in_progress":
                items[-1]["seconds_left"] = seconds_left(session, now)
            if session is not None and state == "submitted":
                items[-1]["score"] = session_score(session.id)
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

    def resume(self, session_id):
        """Everything the workspace needs to reopen an interrupted session (US-17).

        The session clock is untouched: this only reads. Questions are numbered from 1,
        and each carries the student's latest code (final submission, else newest
        snapshot) plus only its visible sample tests.
        """
        session, failure = self.active_session(session_id)
        if failure:
            return failure
        exam = Exam.find_by_id(session.exam_id)
        body = _session_body(session, clock.now())
        body.update(
            status=session.status,
            exam_title=exam.title if exam else "Exam",
            questions=[
                _resume_question(session, number, question)
                for number, question in enumerate(
                    Question.list_for_exam(session.exam_id), start=1)
            ],
        )
        return self.ok(body)

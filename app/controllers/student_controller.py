"""Student pages, and the small JSON endpoint the student dashboard reads."""
from datetime import timedelta

from app.controllers.base_controller import BaseController


def _overview_label(opens_at, state, now):
    """The dashboard's short label: "open now", or the UTC day the exam opens."""
    if opens_at is None or state in ("open", "in_progress"):
        return "open now"
    if opens_at.date() == now.date():
        return "today"
    if opens_at.date() == now.date() + timedelta(days=1):
        return "tomorrow"
    return opens_at.strftime("%a")


class StudentController(BaseController):
    def dashboard(self):
        return self.render("student/dashboard.html")

    def exams(self):
        """My exams (US-12). The list is drawn by student_exams.js from
        GET /api/student/exams; opening this page never starts a timer."""
        return self.render("student/exams.html")

    def practice_bank(self):
        """The filterable practice bank (US-30). The page is untimed and creates no session."""
        return self.render("practice/bank.html")

    def practice_history(self):
        """The student's own practice attempts and pass rate (US-30)."""
        return self.render("practice/history.html")

    def practice_attempt(self, question_id):
        """The untimed practice editor (US-30). It never starts an exam session or timer."""
        from flask import abort
        from app.models.question import Question

        question = Question.find_practice_for_student(question_id, self.current_user.id)
        if question is None:
            abort(404)
        return self.render("practice/attempt.html", question_id=question.id)

    def exam_workspace(self):
        """The exam workspace page (US-13), opened after starting an exam.

        With a running session it opens that session's exam; without one it still renders
        the workspace, so the page is reachable at this URL every time. Auto-save (US-16)
        only runs when the page is opened for a real session, so a session-less visit
        never edits anything.
        """
        from app.models.exam_session import ExamSession
        from app.services import clock

        session = ExamSession.find_active_for_student(self.current_user.id, clock.now())
        if session is None:
            return self.render("student/exam_workspace.html", session_id=None,
                               seconds_left=None, exam_title="")
        return self.exam_workspace_session(session.id)

    def exam_workspace_session(self, session_id):
        """The workspace for one active session (US-13). The session API supplies the
        questions; this page sets the session id and the server-clock time left."""
        from app.models.exam import Exam
        from app.services import clock
        from app.services.sessions import SessionRefused, require_active_session, seconds_left

        try:
            session = require_active_session(session_id, self.current_user.id)
        except SessionRefused:
            # Ended, expired or not mine: the dashboard is the safe place to go.
            return self.redirect_to("student.dashboard")

        exam = Exam.find_by_id(session.exam_id)
        return self.render(
            "student/exam_workspace.html",
            session_id=session.id,
            seconds_left=seconds_left(session, clock.now()),
            exam_title=exam.title if exam else "Exam",
        )

    def exam_instructions(self, exam_id):
        """Bare instructions page (US-12). The frontend team replaces the look later.
        Opening it never starts the exam: only POST /api/exams/<id>/start does."""
        from app.controllers.api.student_exam_api import instructions_for
        from app.models.exam import Exam
        from app.models.exam_session import ExamSession
        from app.services.exam_access import check_student_access

        student_id = self.current_user.id
        exam = check_student_access(Exam.find_by_id(exam_id), student_id)
        session = ExamSession.find_for(exam.id, student_id)
        return self.render("student/exam_instructions.html", exam_id=exam.id,
                           session_id=session.id if session else None,
                           info=instructions_for(exam, student_id))

    def overview(self):
        # Shape expected by static/js/student_dashboard.js. Exams come from
        # /api/student/exams (US-12); practice progress is US-30.
        from app.models.exam import Exam
        from app.models.exam_session import ExamSession
        from app.models.practice_attempt import PracticeAttempt
        from app.models.question import Question
        from app.services import clock
        from app.services.sessions import exam_state

        student = self.current_user
        now = clock.now()
        upcoming = []
        for exam in Exam.list_published_for_student(student.id):
            session = ExamSession.find_for(exam.id, student.id)
            state = exam_state(exam, session, now)
            if state in ("upcoming", "open", "in_progress"):
                upcoming.append({"code": exam.title,
                                 "label": _overview_label(exam.opens_at, state, now)})
        return self.ok({
            "student": {"name": student.name},
            "courses": [],
            "upcomingExams": upcoming,
            "practice": {
                "solved": PracticeAttempt.solved_count_for_student(student.id),
                "total": Question.count_practice(student.id),
            },
        })

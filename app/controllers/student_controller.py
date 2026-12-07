"""Student pages, and the small JSON endpoint the student dashboard reads."""
from flask import g, jsonify, redirect, url_for

from app.controllers.base_controller import BaseController


class StudentController(BaseController):
    def dashboard(self):
        return self.render("student/dashboard.html")

    def exams(self):
        """My exams (US-12). The list is drawn by student_exams.js from
        GET /api/student/exams; opening this page never starts a timer."""
        return self.render("student/exams.html")

    def exam_workspace(self):
        return self.render("student/exam_workspace.html")

    def exam_workspace_session(self, session_id):
        """The workspace for one active session (US-13). The session API supplies the
        questions; this page sets the session id and the server-clock time left."""
        from app.models.exam import Exam
        from app.services import clock
        from app.services.sessions import SessionRefused, require_active_session, seconds_left

        try:
            session = require_active_session(session_id, g.user.id)
        except SessionRefused:
            # Ended, expired or not mine: the dashboard is the safe place to go.
            return redirect(url_for("student.dashboard"))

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

        exam = check_student_access(Exam.find_by_id(exam_id), g.user.id)
        session = ExamSession.find_for(exam.id, g.user.id)
        return self.render("student/exam_instructions.html", exam_id=exam.id,
                           session_id=session.id if session else None,
                           info=instructions_for(exam, g.user.id))

    def overview(self):
        # Shape expected by static/js/student_dashboard.js. Exams come from
        # /api/student/exams (US-12); practice progress is US-30.
        return jsonify(
            student={"name": g.user.name},
            courses=[],
            upcomingExams=[],
            practice={"solved": 0, "total": 0},
        )

"""Student pages, and the small JSON endpoint the student dashboard reads."""
from datetime import timedelta

from flask import request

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
        return self.render("student/dashboard.html", active_page="dashboard")

    def exams(self):
        """My exams (US-12). The list is drawn by student_exams.js from
        GET /api/student/exams; opening this page never starts a timer."""
        return self.render("student/exams.html", active_page="exams")

    def practice_bank(self):
        """The filterable practice bank (US-30). The page is untimed and creates no session.
        It is the same Practice & Homework page as /student/practice."""
        return self._render_practice_page()

    def practice_history(self):
        """The student's own practice attempts and pass rate (US-30)."""
        return self.render("practice/history.html", active_page="practice_history")

    def practice_new(self):
        """Author a practice question for teacher approval (US-60)."""
        if request.method == "POST":
            return self._submit_practice_question()
        return self._render_practice_new()

    def _render_practice_new(self, form=None, tests=None, errors=None, status=200):
        from app.models.question import Question

        defaults = {"title": "", "statement": "", "starter_code": "",
                    "topic": "General", "difficulty": "Medium"}
        context = {
            "active_page": "practice",
            "authored": Question.list_authored_by_student(self.current_user.id),
            "form": {**defaults, **(form or {})},
            "tests": tests or [{"stdin": "", "expected_stdout": "", "is_hidden": False}],
            "errors": errors or [],
        }
        page = self.render("practice/author.html", **context)
        return (page, status) if status != 200 else page

    def _submit_practice_question(self):
        from app.models.question import Question
        from app.models.test_case import TestCase
        from app.services.practice_questions import read_question_form, read_tests

        values, errors = read_question_form(request.form)
        tests, test_errors = read_tests(request.form)
        errors.extend(test_errors)
        if errors:
            return self._render_practice_new(form=values, tests=tests or None,
                                             errors=errors, status=400)

        with self.transaction():
            question = Question.create(
                exam_id=None,
                author_id=self.current_user.id,
                title=values["title"],
                statement=values["statement"],
                starter_code=values["starter_code"],
                topic=values["topic"],
                difficulty=values["difficulty"],
                source="student",
                moderation_status="pending",
            )
            for test in tests:
                TestCase.create(question.id, test["stdin"], test["expected_stdout"],
                                is_hidden=test["is_hidden"])
            self.audit("practice_question_submitted", "question", question.id,
                       {"title": question.title})

        self.flash_message(
            "Practice question submitted. It will appear in the practice bank after a "
            "teacher approves it.")
        return self.redirect_to("student.practice_new")

    def practice_attempt(self, question_id):
        """The untimed practice editor (US-30). It never starts an exam session or timer."""
        from flask import abort
        from app.models.question import Question

        question = Question.find_practice_for_student(question_id, self.current_user.id)
        if question is None:
            abort(404)
        return self._workspace_page(workspace_mode="practice", question_id=question.id,
                                    session_id=None, seconds_left=None, exam_title="")

    def practice_set(self, set_id):
        """Open a teacher-authored practice set in the full multi-question workspace."""
        from flask import abort

        from app.models.practice_set import PracticeSet

        practice_set = PracticeSet.find_by_id(set_id)
        if practice_set is None:
            abort(404)
        if not practice_set.is_available_to_student(self.current_user.id):
            abort(403)
        question_ids = practice_set.question_ids()
        return self._workspace_page(
            workspace_mode="practice_set",
            practice_set_id=practice_set.id,
            practice_set_title=practice_set.title,
            question_id=question_ids[0] if question_ids else None,
            session_id=None,
            seconds_left=None,
            exam_title=practice_set.title,
        )

    def classes(self):
        """My Classes: the classes the student is enrolled in, with each teacher."""
        from app.models.school_class import SchoolClass

        return self.render("student/classes.html", active_page="classes",
                           classes=SchoolClass.list_for_student(self.current_user.id))

    def practice(self):
        """Practice & Homework: assigned homework sets, practice sets and the practice bank."""
        return self._render_practice_page()

    def _render_practice_page(self):
        from app.models.practice_attempt import PracticeAttempt
        from app.models.practice_set import PracticeSet
        from app.services import clock
        from app.services.dashboard_data import class_labels, homework_progress

        student_id = self.current_user.id
        homework = homework_progress(student_id, clock.now())
        sets = PracticeSet.list_for_student(student_id)
        labels = class_labels([item.class_id for item in sets])
        completed_ids = PracticeAttempt.completed_question_ids(student_id, practice_only=True)
        practice_sets = []
        for item in sets:
            question_ids = item.question_ids()
            practice_sets.append({
                "id": item.id,
                "title": item.title,
                "class_name": labels.get(item.class_id, ""),
                "question_count": len(question_ids),
                "completed_count": sum(1 for qid in question_ids if qid in completed_ids),
            })
        return self.render("student/practice.html", active_page="practice",
                           homework=homework, practice_sets=practice_sets, now=clock.now())

    def homework(self, homework_id):
        """US-32: open one homework set in the untimed practice workspace."""
        from flask import abort

        from app.models.homework_assignment import HomeworkAssignment
        from app.services import clock
        from app.services.dashboard_data import class_labels

        homework = HomeworkAssignment.find_by_id(homework_id)
        if homework is None:
            abort(404)
        if not homework.is_assigned_to_student(self.current_user.id):
            abort(403)

        question_ids = homework.question_ids()
        now = clock.now()
        return self._workspace_page(
            workspace_mode="homework",
            homework_id=homework.id,
            homework_title=homework.title,
            homework_class=class_labels([homework.class_id]).get(homework.class_id, ""),
            homework_due_at=homework.due_at,
            homework_due_iso=HomeworkAssignment.iso(homework.due_at),
            homework_due_text=(homework.due_at.strftime("%Y-%m-%d %H:%M UTC")
                               if homework.due_at else "No due date"),
            homework_is_late=homework.is_late(now),
            question_id=question_ids[0] if question_ids else None,
            session_id=None,
            seconds_left=None,
            exam_title=homework.title,
        )

    def discussion(self):
        """Class discussion boards for the student's classes (US-34)."""
        from app.models.exam_session import ExamSession
        from app.models.school_class import SchoolClass
        from app.services import clock

        classes = [{"id": school_class.id, "name": school_class.name,
                    "section": school_class.section}
                   for school_class in SchoolClass.list_for_student(self.current_user.id)]
        exam_blocked = bool(ExamSession.active_for_student(self.current_user.id, clock.now()))
        return self.render("student/discussion.html", active_page="discussion",
                           discussion_classes=classes, exam_blocked=exam_blocked)

    def submissions(self):
        """Submissions & Feedback: one row per finished exam with the whole exam's score.
        An exam is submitted as a whole (US-18), so it is marked as a whole: the total shows
        once every answer is graded, and an answer still grading is never counted as zero.
        Each row opens that exam's result page."""
        from app.models.exam import Exam
        from app.models.exam_session import ExamSession
        from app.services.results import build_student_result

        sessions = [session for session in ExamSession.find_all_where(
                        student_id=self.current_user.id)
                    if session.status != "active"]
        sessions.sort(key=lambda s: (s.submitted_at or s.deadline_at, s.id), reverse=True)
        exams = []
        for session in sessions:
            exam = Exam.find_by_id(session.exam_id)
            if exam is None:
                continue
            result = build_student_result(exam, session)
            exams.append({
                "exam_id": exam.id,
                "title": exam.title,
                "submitted_at": session.submitted_at or session.deadline_at,
                "answers": result["answered"],
                "waiting": result["waiting"],
                "retrying": result["retrying"],
                "score_text": result["score_text"],
                "overridden": result["overridden"],
                "auto_submitted": result["auto_submitted"],
                "has_feedback": any(item["comment"] for item in result["questions"]),
            })
        return self.render("student/submissions.html", active_page="submissions",
                           exams=exams)

    def exam_result(self, exam_id):
        """One finished exam's result for the student who sat it (#60): the whole exam's
        score, and per question the tests passed, each test's status, the teacher's comment
        and the code that was sent. A student with no finished session here gets the
        instructions page, which says where they stand."""
        from flask import abort

        from app.models.exam import Exam
        from app.models.exam_session import ExamSession
        from app.services.results import build_student_result

        exam = Exam.find_by_id(exam_id)
        if exam is None:
            abort(404)
        session = ExamSession.find_for(exam.id, self.current_user.id)
        if session is None or session.status == "active":
            return self.redirect_to("student.exam_instructions", exam_id=exam.id)
        return self.render("student/exam_result.html", active_page="submissions",
                           exam=exam, session=session,
                           submitted_at=session.submitted_at or session.deadline_at,
                           result=build_student_result(exam, session))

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
            return self._workspace_page(session_id=None, seconds_left=None, exam_title="",
                                        resumed=False)
        return self.exam_workspace_session(session.id)

    def _workspace_page(self, **context):
        """The workspace HTML, cross-origin isolated so the live Python console can pause
        at input() (US-15, see app/services/isolation.py)."""
        from flask import make_response

        from app.services.isolation import isolate

        return isolate(make_response(self.render("student/exam_workspace.html", **context)))

    def exam_workspace_session(self, session_id):
        """The workspace for one active session (US-13). The session API supplies the
        questions; this page sets the session id and the server-clock time left."""
        from app.models.exam import Exam
        from app.models.integrity_event import IntegrityEvent
        from app.models.school_class import SchoolClass
        from app.services import clock
        from app.services.sessions import SessionRefused, require_active_session, seconds_left

        try:
            session = require_active_session(session_id, self.current_user.id)
        except SessionRefused:
            # Ended, expired or not mine: the dashboard is the safe place to go.
            return self.redirect_to("student.dashboard")

        exam = Exam.find_by_id(session.exam_id)
        exam_classes = set(exam.class_ids()) if exam else set()
        course_name = ", ".join(
            f"{school_class.name} {school_class.section}"
            for school_class in SchoolClass.list_for_student(self.current_user.id)
            if school_class.id in exam_classes)
        # The whole span of this session (start to deadline), for the time-used bar only.
        total_seconds = None
        if session.started_at and session.deadline_at:
            total_seconds = max(0, int((session.deadline_at - session.started_at).total_seconds()))
        return self._workspace_page(
            course_name=course_name,
            session_id=session.id,
            seconds_left=seconds_left(session, clock.now()),
            total_seconds=total_seconds,
            exam_title=exam.title if exam else "Exam",
            resumed=True,
            tab_warning_after=exam.tab_warning_after if exam else 3,
            tab_switches=IntegrityEvent.count_where(session_id=session.id,
                                                    event_type="tab_blur"),
        )

    def exam_instructions(self, exam_id):
        """The instructions page (US-12).
        Opening it never starts the exam: only POST /api/exams/<id>/start does."""
        from app.controllers.api.student_exam_api import instructions_for
        from app.models.exam import Exam
        from app.models.exam_session import ExamSession
        from app.services.exam_access import check_student_access

        from app.models.user import User
        from app.services import clock
        from app.services.sessions import seconds_left

        student_id = self.current_user.id
        exam = check_student_access(Exam.find_by_id(exam_id), student_id)
        session = ExamSession.find_for(exam.id, student_id)
        now = clock.now()
        classes = Exam.classes_for_student(student_id).get(exam.id, [])
        teacher = User.find_by_id(exam.teacher_id)
        opens_in = None
        if exam.opens_at is not None and exam.opens_at > now:
            minutes = int((exam.opens_at - now).total_seconds() // 60)
            days, hours, mins = minutes // 1440, (minutes % 1440) // 60, minutes % 60
            opens_in = (f"{days}d {hours:02d}h" if days else
                        f"{hours}h {mins:02d}m" if hours else f"{mins}m")
        return self.render(
            "student/exam_instructions.html", active_page="exams", exam_id=exam.id,
            session_id=session.id if session else None,
            info=instructions_for(exam, student_id),
            # read-only extras for the page's wording: who set it, when it opens and closes,
            # and where the student's own session stands
            class_names=", ".join(f"{c['name']} {c['section']}".strip() for c in classes),
            teacher_name=teacher.name if teacher else "",
            opens_at=exam.opens_at, closes_at=exam.closes_at, opens_in=opens_in,
            started_at=session.started_at if session else None,
            submitted_at=session.submitted_at if session else None,
            seconds_left=(seconds_left(session, now)
                          if session is not None and session.status == "active" else None))

    def overview(self):
        # Shape expected by static/js/student_dashboard.js. Exams come from
        # /api/student/exams (US-12); practice progress is US-30. "courses" are the classes
        # the admin put me in, with their teacher, so the student can see who their exams
        # come from.
        from app.models.exam import Exam
        from app.models.exam_session import ExamSession
        from app.models.practice_attempt import PracticeAttempt
        from app.models.question import Question
        from app.models.school_class import SchoolClass
        from app.services import clock
        from app.services.auto_submit import finalise_expired
        from app.services.sessions import exam_state

        student = self.current_user
        finalise_expired(student.id)
        now = clock.now()
        upcoming = []
        for exam in Exam.list_published_for_student(student.id):
            session = ExamSession.find_for(exam.id, student.id)
            state = exam_state(exam, session, now)
            if state in ("upcoming", "open", "in_progress"):
                upcoming.append({"code": exam.title,
                                 "label": _overview_label(exam.opens_at, state, now)})
        courses = [{"code": f"{school_class.name} {school_class.section}",
                    "teacher": school_class.teacher_name}
                   for school_class in SchoolClass.list_for_student(student.id)]
        # The dashboard's "Coming up" and "Recent results" (read-only, see services/dashboard_data)
        from app.models.base_model import BaseModel
        from app.services.dashboard_data import (homework_progress, latest_exam_result,
                                                 latest_practice_attempt)
        iso = BaseModel.iso
        homework = [dict(item, due_at=iso(item["due_at"]))
                    for item in homework_progress(student.id, now)]
        result = latest_exam_result(student.id)
        if result:
            result = dict(result, graded_at=iso(result["graded_at"]),
                          submitted_at=iso(result["submitted_at"]))
        attempt = latest_practice_attempt(student.id)
        if attempt:
            attempt = dict(attempt, attempted_at=iso(attempt["attempted_at"]))
        return self.ok({
            "student": {"name": student.name},
            "courses": courses,
            "upcomingExams": upcoming,
            "practice": {
                "solved": PracticeAttempt.solved_count_for_student(student.id),
                "total": Question.count_practice(student.id),
            },
            "homework": homework,
            "recentResult": result,
            "recentPractice": attempt,
        })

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
        """The filterable practice bank (US-30). The page is untimed and creates no session."""
        return self.render("practice/bank.html", active_page="practice")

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

<<<<<<< HEAD
    def homework(self, homework_id):
        """Homework in the same untimed editor as practice, with its due date (US-59)."""
        from flask import abort
        from app.models.homework_assignment import HomeworkAssignment
        from app.services import clock

        homework = HomeworkAssignment.find_by_id(homework_id)
        if homework is None:
            abort(404)
        if not homework.is_assigned_to_student(self.current_user.id):
            abort(403)
        questions = homework.questions()
        now = clock.now()
        due_display = (homework.due_at.strftime("%Y-%m-%d %H:%M UTC")
                       if homework.due_at is not None else "No due date")
        return self._workspace_page(
            workspace_mode="homework",
            homework_id=homework.id,
            homework_title=homework.title,
            question_id=questions[0].id if questions else "",
            session_id=None,
            seconds_left=None,
            exam_title=homework.title,
            due_at=self.iso_datetime(homework.due_at),
            due_display=due_display,
            is_late=homework.is_late(now),
        )

    @staticmethod
    def iso_datetime(value):
        return value.isoformat() if value is not None else ""

=======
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

>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36
    def classes(self):
        """My Classes: the classes the student is enrolled in, with each teacher."""
        from app.models.school_class import SchoolClass

        return self.render("student/classes.html", active_page="classes",
                           classes=SchoolClass.list_for_student(self.current_user.id))

    def practice(self):
<<<<<<< HEAD
        """Practice & Homework: the student's assigned homework and practice links."""
        from app.models.homework_assignment import HomeworkAssignment

        return self.render("student/practice.html", active_page="practice",
                           homeworks=HomeworkAssignment.list_for_student(self.current_user.id))
=======
        """Practice & Homework: assigned homework sets, practice sets and bank links."""
        from app.models.homework_assignment import HomeworkAssignment
        from app.models.practice_set import PracticeSet
        from app.services import clock

        now = clock.now()
        homework = []
        for item in HomeworkAssignment.list_for_student(self.current_user.id):
            due = item.due_at
            homework.append({
                "id": item.id,
                "title": item.title,
                "due_at": due,
                "due_text": due.strftime("%Y-%m-%d %H:%M UTC") if due else "No due date",
                "is_late": item.is_late(now),
                "question_count": len(item.question_ids()),
            })
        practice_sets = []
        for item in PracticeSet.list_for_student(self.current_user.id):
            practice_sets.append({
                "id": item.id,
                "title": item.title,
                "question_count": len(item.question_ids()),
            })
        return self.render("student/practice.html", active_page="practice",
                           homework=homework, practice_sets=practice_sets)

    def homework(self, homework_id):
        """US-32: open one homework set in the untimed practice workspace."""
        from flask import abort

        from app.models.homework_assignment import HomeworkAssignment
        from app.services import clock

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
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36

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
        """Submissions & Feedback: the student's final exam submissions and their results."""
        from app.database import get_db
        from app.services.results import score_text

        rows = get_db().fetch_all(
            """SELECT s.id, s.submitted_at, s.status, s.auto_score, s.tests_passed,
                      s.tests_total, q.title AS question_title, q.points, e.title AS exam_title,
                      o.manual_score
               FROM submissions s
               JOIN exam_sessions es ON es.id = s.session_id
               JOIN questions q ON q.id = s.question_id
               JOIN exams e ON e.id = q.exam_id
               LEFT JOIN grade_overrides o ON o.submission_id = s.id
               WHERE es.student_id = %s AND s.is_final = 1
               ORDER BY s.submitted_at DESC, s.id DESC""",
            (self.current_user.id,))
        status_labels = {"queued": "Grading in progress", "running": "Grading in progress",
                         "graded": "Graded", "error": "Grading failed"}
        submissions = []
        for row in rows:
            submissions.append({
                "exam": row["exam_title"],
                "question": row["question_title"],
                "submitted_at": (row["submitted_at"].strftime("%Y-%m-%d %H:%M")
                                 if hasattr(row["submitted_at"], "strftime")
                                 else str(row["submitted_at"] or "")),
                "status": row["status"],
                "status_label": status_labels.get(row["status"], row["status"]),
                "score_text": score_text(row["status"], row["auto_score"],
                                         row["manual_score"], row["points"]),
                "overridden": row["manual_score"] is not None,
            })
        return self.render("student/submissions.html", active_page="submissions",
                           submissions=submissions)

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
            f"{school_class.name} – {school_class.section}"
            for school_class in SchoolClass.list_for_student(self.current_user.id)
            if school_class.id in exam_classes)
        return self._workspace_page(
            course_name=course_name,
            session_id=session.id,
            seconds_left=seconds_left(session, clock.now()),
            exam_title=exam.title if exam else "Exam",
            resumed=True,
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
        courses = [{"code": f"{school_class.name} – {school_class.section}",
                    "teacher": school_class.teacher_name}
                   for school_class in SchoolClass.list_for_student(student.id)]
        return self.ok({
            "student": {"name": student.name},
            "courses": courses,
            "upcomingExams": upcoming,
            "practice": {
                "solved": PracticeAttempt.solved_count_for_student(student.id),
                "total": Question.count_practice(student.id),
            },
        })

"""Teacher pages: dashboard, live monitor, results/export and submission review/override."""
import csv
import io
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from flask import Response, abort, current_app, request

from app.controllers.base_controller import BaseController
from app.database import get_db
from app.models.exam import Exam
from app.models.homework_assignment import HomeworkAssignment
from app.models.exam_session import ExamSession
from app.models.grade_override import GradeOverride
from app.models.question import Question
from app.models.school_class import SchoolClass
from app.models.similarity_pair import (
    MAX_REVIEW_NOTE_CHARS, REVIEW_DECISIONS, SimilarityPair)
from app.models.submission import Submission
from app.models.submission_result import SubmissionResult
from app.models.test_case import TestCase
from app.models.user import User
from app.services import clock
from app.services.homework import build_attempt_matrix, teacher_homework_rows
from app.services.results import attempt_label, build_results, score_text, status_label
from app.services.similarity import (
    analyse_question, list_eligible_submissions, snapshot_hash)

MAX_COMMENT = 2000
SCORE_STEP = Decimal("0.01")


def _csv_filename(title):
    """Exam title + UTC server date, with characters unsafe in filenames removed."""
    date_text = clock.now().strftime("%Y-%m-%d")
    safe = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", title)
    safe = re.sub(r"\s+", " ", safe).strip().strip(".") or "exam"
    if not safe.isascii():
        safe = safe.encode("ascii", "ignore").decode()
        safe = re.sub(r"\s+", " ", safe).strip().strip(".") or "exam"
    return f"{safe}_{date_text}.csv"


def _homework_rows(homeworks):
    """The teacher's homework list with its class label and question count (US-58)."""
    from app.services.dashboard_data import class_labels

    labels = class_labels([homework.class_id for homework in homeworks])
    return [{
        "id": homework.id,
        "title": homework.title,
        "class_label": labels.get(homework.class_id, ""),
        "question_count": len(homework.question_ids()),
        "due_at": homework.due_at,
    } for homework in homeworks]


def _review_results(submission_id):
    """Join stored results with current test-case data for teacher review (US-23)."""
    rows = []
    for result in SubmissionResult.for_submission(submission_id):
        test_case = (TestCase.find_by_id(result.test_case_id)
                     if result.test_case_id is not None else None)
        rows.append({
            "position": result.position,
            "is_hidden": result.is_hidden,
            "status": result.status,
            "stdin": test_case.stdin if test_case is not None else None,
            "expected_stdout": test_case.expected_stdout if test_case is not None else None,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "time_ms": result.time_ms,
            "memory_kb": result.memory_kb,
            "test_missing": test_case is None,
        })
    return rows


class TeacherController(BaseController):
    def dashboard(self):
        return self.render("teacher/dashboard.html", extension_page=False,
                           active_page="dashboard")

    def practice_bank(self):
        """Teacher authoring for exam-less practice questions (US-30)."""
        return self.render("teacher/practice.html", active_page="practice_bank")

    def homework_list(self):
        """Homework assigned by this teacher (US-31)."""
        return self.render("teacher/homework_list.html", active_page="homework",
                           homeworks=teacher_homework_rows(self.current_user.id))

    def assign_homework(self):
        """Form for assigning practice questions to one of the teacher's classes (US-31)."""
        classes = SchoolClass.list_for_teacher(self.current_user.id)
        questions = Question.list_practice()
        return self.render("teacher/assign_homework.html", active_page="homework",
                           classes=classes, questions=questions)

    def homework_detail(self, homework_id):
        """Attempt matrix for one homework owned by this teacher (US-31)."""
        homework = self._owned_homework(homework_id)
        school_class = SchoolClass.find_by_id(homework.class_id)
        return self.render("teacher/homework_detail.html", active_page="homework",
                           homework=homework, school_class=school_class,
                           matrix=build_attempt_matrix(homework))

    def practice_moderation(self):
        """Pending student-authored practice questions from this teacher's classes (US-61)."""
        return self.render("teacher/practice_moderation.html", active_page="moderation",
                           **self._moderation_context())

    def moderate_question(self, question_id):
        """Save edits, approve (publishes to the bank) or reject with a reason (US-61)."""
        from app.services.practice_questions import read_question_form, read_rejection_reason
        from app.services.practice_questions import read_tests

        question = self._moderatable_question(question_id)
        action = (self.form_value("action") or "").strip()
        if action not in ("save", "approve", "reject", "check"):
            abort(400)

        if action == "check":
            return self._moderation_check(question)

        if action == "reject":
            reason, errors = read_rejection_reason(request.form)
            if errors:
                # #64: the message goes next to the reason box, not only in a banner
                return self._moderation_error(question, None, reason_error=" ".join(errors))
            with self.transaction():
                question.save(moderation_status="rejected", rejection_reason=reason,
                              approved_at=None)
                self.audit("practice_question_rejected", "question", question.id,
                           {"reason": reason})
            self.flash_message("Question rejected. The author can see your reason.")
            return self.redirect_to("teacher.practice_moderation")

        values, errors = read_question_form(request.form)
        tests, test_errors = read_tests(request.form)
        errors.extend(test_errors)
        if errors:
            return self._moderation_error(question, " ".join(errors), tests)

        with self.transaction():
            # topic and difficulty change only when the form sent them (#54)
            sorting = {name: values[name] for name in ("topic", "difficulty")
                       if request.form.get(name) is not None}
            question.save(title=values["title"], statement=values["statement"],
                          starter_code=values["starter_code"], **sorting)
            for test in TestCase.all_for_question(question.id):
                TestCase.delete(test.id)
            for test in tests:
                TestCase.create(question.id, test["stdin"], test["expected_stdout"],
                                is_hidden=test["is_hidden"])
            if action == "approve":
                question.save(moderation_status="approved", approved_at=clock.now(),
                              rejection_reason=None)
                self.audit("practice_question_approved", "question", question.id,
                           {"title": question.title, "test_count": len(tests)})
            else:
                self.audit("practice_question_edited", "question", question.id,
                           {"title": question.title, "test_count": len(tests)})

        if action == "approve":
            self.flash_message("Question approved and published to the practice bank.")
        else:
            self.flash_message("Question edits saved.")
        return self.redirect_to("teacher.practice_moderation")

    def _moderatable_question(self, question_id):
        """A pending student practice question whose author is in this teacher's class."""
        question = Question.find_by_id(question_id)
        if question is None or question.exam_id is not None or question.source != "student":
            abort(404)
        if not SchoolClass.teacher_teaches_student(self.current_user.id, question.author_id):
            abort(403)
        if question.moderation_status != "pending":
            abort(409, description="This question has already been moderated.")
        return question

    def _moderation_context(self, **extra):
        pending = []
        for entry in Question.list_pending_for_teacher(self.current_user.id):
            question = entry["question"]
            pending.append({
                "question": question,
                "author_name": entry["author_name"],
                "author_email": entry["author_email"],
                "tests": TestCase.all_for_question(question.id),
            })
        return {"pending": pending,
                "history": Question.list_moderated_for_teacher(self.current_user.id),
                "topics": Question.practice_topics(), **extra}

    def _submitted_form(self, question, tests=None):
        """What the teacher typed, so a refused or checked form keeps every edit."""
        from app.services.practice_questions import read_tests

        if tests is None:
            tests, _ = read_tests(request.form)
        return {
            "question_id": question.id,
            "title": self.form_value("title"),
            "topic": self.form_value("topic"),
            "difficulty": self.form_value("difficulty"),
            "statement": self.form_value("statement"),
            "starter_code": self.form_value("starter_code"),
            "reference_code": self.form_value("reference_code"),
            "rejection_reason": self.form_value("rejection_reason"),
            "tests": tests or [{"stdin": "", "expected_stdout": "", "is_hidden": False}],
        }

    def _moderation_error(self, question, message, tests=None, reason_error=None):
        page = self.render("teacher/practice_moderation.html", active_page="moderation",
                           error=message, reason_error=reason_error,
                           submitted=self._submitted_form(question, tests),
                           **self._moderation_context())
        return page, 400

    def _moderation_check(self, question):
        """#54: run a reference answer against the tests as edited, before approving.
        Nothing is saved; Judge0 runs it like a practice attempt."""
        from app.services.judge0_client import Judge0Error, Judge0Unavailable
        from app.services.practice_questions import read_tests
        from app.services.sandbox import TestCase as SandboxCase, run_tests

        tests, test_errors = read_tests(request.form)
        submitted = self._submitted_form(question, tests)
        code = submitted["reference_code"] or ""
        check = {"question_id": question.id, "results": [], "error": None}
        if not code.strip():
            check["error"] = "Paste an answer that should pass, then run the tests."
        elif test_errors:
            check["error"] = " ".join(test_errors)
        else:
            try:
                results = run_tests(code, [
                    SandboxCase(id=index, stdin=test["stdin"],
                                expected_output=test["expected_stdout"])
                    for index, test in enumerate(tests, start=1)])
                check["results"] = [
                    {"position": index, "is_hidden": test["is_hidden"], "status": result.status,
                     "stdout": result.stdout, "time_ms": result.time_ms}
                    for index, (test, result) in enumerate(zip(tests, results), start=1)]
            except Judge0Unavailable:
                check["error"] = "The grader isn't reachable right now. Try again in a moment."
            except Judge0Error as problem:
                check["error"] = f"The grader couldn't run it: {problem}"
        return self.render("teacher/practice_moderation.html", active_page="moderation",
                           submitted=submitted, check=check, **self._moderation_context())

    def homework_new(self):
        """Teacher: create a homework assignment for one of their classes (US-58)."""
        if request.method == "POST":
            return self._save_homework(None)
        return self._render_homework_form()

    def homework_edit(self, homework_id):
        """Teacher: edit an existing homework assignment."""
        from app.models.homework_assignment import HomeworkAssignment

        homework = HomeworkAssignment.find_by_id(homework_id)
        if homework is None:
            abort(404)
        if homework.teacher_id != self.current_user.id:
            abort(403)
        if request.method == "POST":
            return self._save_homework(homework)
        return self._render_homework_form(homework)

    def _render_homework_form(self, homework=None, *, form=None, selected=None, errors=None,
                              status=200):
        from app.models.homework_assignment import HomeworkAssignment

        classes = SchoolClass.list_for_teacher(self.current_user.id)
        questions = list(Question.list_authored_practice(self.current_user.id))
        seen = {question.id for question in questions}
        if homework is not None:
            for question in homework.questions():
                if question.id not in seen:
                    questions.append(question)
                    seen.add(question.id)
        selected_ids = set(selected or [])
        if form is None:
            due_at = homework.due_at if homework is not None else None
            form = {
                "title": homework.title if homework is not None else "",
                "class_id": homework.class_id if homework is not None else "",
                # UTC with a Z; homework_form.js shows it in the teacher's own time.
                "due_at": due_at.strftime("%Y-%m-%dT%H:%M:00Z") if due_at is not None else "",
            }
            if homework is not None and not selected_ids:
                selected_ids = set(homework.question_ids())
        context = {
            "active_page": "homework",
            "homework": homework,
            "classes": classes,
            "questions": questions,
            "form": form,
            "selected_ids": selected_ids,
            "errors": errors or [],
            "homeworks": _homework_rows(HomeworkAssignment.list_for_teacher(self.current_user.id)),
        }
        page = self.render("teacher/homework_form.html", **context)
        return (page, status) if status != 200 else page

    def _save_homework(self, homework):
        from app.models.homework_assignment import HomeworkAssignment
        from app.services.homework import read_homework_form

        values, errors = read_homework_form(request.form, self.current_user.id)
        raw_selected = request.form.getlist("question_ids") or request.form.getlist(
            "question_ids[]")
        selected = []
        for value in raw_selected:
            try:
                selected.append(int(value))
            except (TypeError, ValueError):
                pass
        if errors:
            return self._render_homework_form(
                homework,
                form={"title": self.form_value("title"),
                      "class_id": self.form_value("class_id"),
                      "due_at": self.form_value("due_at")},
                selected=selected, errors=errors, status=400)

        with self.transaction():
            if homework is None:
                homework = HomeworkAssignment.create(
                    self.current_user.id, values["class_id"], values["title"],
                    values["due_at"])
                homework.set_questions(values["question_ids"])
                self.audit("homework_assigned", "homework", homework.id,
                           {"title": homework.title, "class_id": homework.class_id,
                            "question_count": len(values["question_ids"])})
                message = "Homework assigned to the class."
            else:
                homework = homework.save(title=values["title"], class_id=values["class_id"],
                                         due_at=values["due_at"])
                homework.set_questions(values["question_ids"])
                self.audit("homework_updated", "homework", homework.id,
                           {"title": homework.title, "class_id": homework.class_id,
                            "question_count": len(values["question_ids"])})
                message = "Homework updated."
        self.flash_message(message)
        return self.redirect_to("teacher.homework_new")

    def dashboard_extension(self):
        return self.render("teacher/dashboard.html", extension_page=True,
                           active_page="dashboard")

    def exam_monitor(self, exam_id):
        """Live progress and integrity signals for one exam (US-27)."""
        exam = self._owned_exam(exam_id)
        monitor_exams = self._monitor_exam_options(exam)
        if self.current_user.role == "admin":
            nav = {"users": len(User.list_all()), "classes": len(SchoolClass.list_all())}
            return self.render("admin/live_monitor.html", exam=exam,
                               monitor_exams=monitor_exams,
                               active_page="monitor", nav=nav)
        return self.render("teacher/live_monitor.html", exam=exam,
                           monitor_exams=monitor_exams,
                           active_page="monitor")

    def exam_results(self, exam_id):
        """One row per assigned student, one column per question plus a total."""
        exam = self._owned_exam(exam_id)
        return self.render("teacher/results.html", exam=exam, **build_results(exam))

    def exam_results_export(self, exam_id):
        """CSV download with effective scores (overrides win), named for title + date."""
        exam = self._owned_exam(exam_id)
        matrix = build_results(exam)
        questions = matrix["questions"]
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(["Name", "Email"]
                        + [f"Q{question.position}" for question in questions]
                        + ["Total", "Status", "Overridden"])
        for row in matrix["rows"]:
            started = row["session_id"] is not None
            overridden = [f"Q{cell['position']}" for cell in row["cells"] if cell["overridden"]]
            writer.writerow(
                [row["name"], row["email"]]
                + ["" if cell["score"] is None else f"{cell['score']:.2f}"
                   for cell in row["cells"]]
                # A student who never started has no total, which is not a zero (US-26).
                + [f"{row['total']:.2f}" if started else "",
                   attempt_label(row["session_status"], row["auto_submitted"]),
                   "; ".join(overridden)])
        response = Response(output.getvalue(), mimetype="text/csv")
        response.headers["Content-Disposition"] = (
            f'attachment; filename="{_csv_filename(exam.title)}"')
        response.headers["Cache-Control"] = "no-store"
        return response

    def submission_review(self, submission_id):
        """One student's code, test results and override form."""
        submission, session, exam = self._owned_submission(submission_id)
        return self.render("teacher/submission_review.html",
                           **self._review_context(submission, session, exam))

    def override_submission_score(self, submission_id):
        """Save a manual score for one submission without touching auto_score."""
        submission, session, exam = self._owned_submission(submission_id)
        question = Question.find_by_id(submission.question_id)
        if question is None:
            abort(404)

        manual_raw = (self.form_value("manual_score") or "").strip()
        comment = (self.form_value("comment") or "").strip()
        max_score = Decimal(str(question.points))
        score, error = self._parse_manual_score(manual_raw, max_score)
        if error is None and len(comment) > MAX_COMMENT:
            error = f"Comment must be {MAX_COMMENT} characters or fewer."

        # the grading page's per-student view sends the teacher back there, to this question
        back_to_attempt = self.form_value("return_to") == "attempt"
        if error is not None:
            if back_to_attempt:
                context = self._attempt_context(
                    exam, session, errors={submission.id: (manual_raw, comment, error)})
                return self.render("teacher/grade_attempt.html", active_page="grading",
                                   **context), 400
            context = self._review_context(
                submission, session, exam, manual_value=manual_raw,
                comment_value=comment, error=error)
            return self.render("teacher/submission_review.html", **context), 400

        with self.transaction():
            GradeOverride.save_for(submission.id, self.current_user.id, score,
                                   comment or None)
            self.audit("grade_override", "submission", submission.id, {
                "question_id": question.id,
                "manual_score": float(score),
                "auto_score": (float(submission.auto_score)
                               if submission.auto_score is not None else None),
                "comment": comment or None,
            })
        self.flash_message("Score override saved.")
        if back_to_attempt:
            return self.redirect_to("teacher.grade_attempt", session_id=session.id,
                                    _anchor=f"q{question.position}")
        return self.redirect_to("teacher.submission_review", submission_id=submission.id)

    # ------------------------------------------------------------------ similarity
    def exam_similarity(self, exam_id):
        """Feature screen for local token similarity; viewable in Off and On states."""
        exam = self._owned_exam(exam_id)
        enabled = bool(exam.similarity_enabled)
        context = {
            "exam": exam,
            "active_page": "similarity",
            "enabled": enabled,
            "threshold": float(current_app.config.get(
                "SIMILARITY_FLAG_THRESHOLD", 0.75)),
            "privacy_note": (
                "Privacy note: comparison runs locally on this server using Python token "
                "analysis. Student names, emails, grades and hidden tests are never part "
                "of the comparison, and no code leaves the server."
            ),
            "questions": [],
        }
        if enabled:
            context["questions"] = self._similarity_questions(exam)
        return self.render("teacher/similarity.html", **context)

    def toggle_exam_similarity(self, exam_id):
        """Enable or disable the local similarity feature for one exam."""
        exam = self._owned_exam(exam_id)
        enabled = self._parse_toggle()
        previous = bool(exam.similarity_enabled)
        if enabled != previous:
            with self.transaction():
                exam = exam.set_similarity_enabled(enabled)
                self.audit("similarity_toggle", "exam", exam.id, {
                    "old_enabled": previous,
                    "new_enabled": enabled,
                })
                if enabled:
                    for question in Question.list_for_exam(exam.id):
                        if question.similarity_enabled:
                            analyse_question(question)
            self.flash_message(
                "Similarity detection enabled for this exam."
                if enabled else "Similarity detection disabled for this exam.")
        else:
            self.flash_message(
                "Similarity detection is already "
                + ("enabled." if enabled else "disabled."))
        return self.redirect_to("teacher.exam_similarity", exam_id=exam.id)

    def toggle_question_similarity(self, exam_id, question_id):
        """Opt one question of an enabled exam in or out of similarity detection."""
        exam = self._owned_exam(exam_id)
        if not exam.similarity_enabled:
            abort(403)
        question = Question.find_by_id(question_id)
        if question is None or question.exam_id != exam.id:
            abort(404)
        enabled = self._parse_toggle()
        previous = bool(question.similarity_enabled)
        if enabled != previous:
            with self.transaction():
                question = question.set_similarity_enabled(enabled)
                self.audit("similarity_question_toggle", "question", question.id, {
                    "exam_id": exam.id,
                    "old_enabled": previous,
                    "new_enabled": enabled,
                })
                if enabled:
                    analyse_question(question)
            self.flash_message(
                "Similarity detection enabled for this question."
                if enabled else "Similarity detection disabled for this question.")
        else:
            self.flash_message(
                "Similarity detection is already "
                + ("enabled for this question." if enabled
                   else "disabled for this question."))
        return self.redirect_to("teacher.exam_similarity", exam_id=exam.id)

    def refresh_exam_similarity(self, exam_id):
        """Recompute every opted-in question; unchanged snapshots reuse stored rows."""
        exam = self._owned_exam(exam_id)
        if not exam.similarity_enabled:
            abort(403)
        question_ids = []
        with self.transaction():
            for question in Question.list_for_exam(exam.id):
                if question.similarity_enabled:
                    question_ids.append(question.id)
                    analyse_question(question)
            self.audit("similarity_refresh", "exam", exam.id, {
                "question_ids": question_ids,
            })
        if question_ids:
            self.flash_message("Similarity analysis refreshed.")
        else:
            self.flash_message("No questions are opted in for similarity detection.",
                               "error")
        return self.redirect_to("teacher.exam_similarity", exam_id=exam.id)

    def similarity_pair(self, pair_id):
        """Pair detail; redirects to the feature screen unless the pair is current."""
        pair, exam = self._owned_similarity_pair(pair_id)
        if not self._pair_is_current_and_enabled(pair, exam):
            self.flash_message(
                "Similarity detection is not enabled for this pair.", "error")
            return self.redirect_to("teacher.exam_similarity", exam_id=exam.id)
        return self.render("teacher/similarity_pair.html", active_page="similarity",
                           **self._similarity_pair_context(pair, exam))

    def review_similarity_pair(self, pair_id):
        """Record a teacher's dismiss or follow-up decision on one current pair."""
        pair, exam = self._owned_similarity_pair(pair_id)
        if not self._pair_is_current_and_enabled(pair, exam):
            abort(403)
        decision = (self.form_value("decision")
                    or self.form_value("review_decision") or "").strip()
        note = (self.form_value("note") or "").strip()
        error = None
        if decision not in REVIEW_DECISIONS:
            error = "Choose dismiss or follow up."
        elif len(note) > MAX_REVIEW_NOTE_CHARS:
            error = f"Note must be {MAX_REVIEW_NOTE_CHARS} characters or fewer."
        if error is not None:
            return self.render(
                "teacher/similarity_pair.html", active_page="similarity",
                **self._similarity_pair_context(
                    pair, exam, note_value=note, error=error)), 400
        with self.transaction():
            pair.record_review(decision, self.current_user.id, note or None)
            self.audit("similarity_review", "similarity_pair", pair.id, {
                "exam_id": exam.id,
                "question_id": pair.question_id,
                "decision": decision,
                "note": note or None,
            })
        self.flash_message("Review saved.")
        return self.redirect_to("teacher.similarity_pair", pair_id=pair.id)

    def _owned_similarity_pair(self, pair_id):
        pair = SimilarityPair.find_by_id(pair_id)
        if pair is None:
            abort(404)
        exam = Exam.find_by_id(pair.exam_id)
        if exam is None:
            abort(404)
        if not exam.is_owned_by(self.current_user):
            abort(403)
        return pair, exam

    @staticmethod
    def _pair_is_current_and_enabled(pair, exam):
        if not exam.similarity_enabled:
            return False
        question = Question.find_by_id(pair.question_id)
        if (question is None or question.exam_id != exam.id
                or not question.similarity_enabled):
            return False
        submissions = list_eligible_submissions(question.id)
        return pair.snapshot_hash == snapshot_hash(submissions)

    def _similarity_questions(self, exam):
        """Per-question status and flagged pairs for the On-state feature screen."""
        questions = []
        for question in Question.list_for_exam(exam.id):
            item = {
                "id": question.id,
                "position": question.position,
                "title": question.title,
                "similarity_enabled": bool(question.similarity_enabled),
                "status": "not_opted_in",
                "status_label": "Not opted in",
                "eligible_count": 0,
                "flagged_pairs": [],
            }
            if question.similarity_enabled:
                result = analyse_question(question)
                item["eligible_count"] = result.eligible_count
                if result.eligible_count < 2:
                    item["status"] = "not_enough_submissions"
                    item["status_label"] = "Not enough submissions"
                else:
                    item["status"] = "done"
                    item["status_label"] = "Done"
                    item["flagged_pairs"] = self._flagged_pair_rows(
                        [pair for pair in result.pairs if pair.flagged])
            questions.append(item)
        return questions

    def _flagged_pair_rows(self, pairs):
        ids = sorted({pair.submission_a_id for pair in pairs}
                     | {pair.submission_b_id for pair in pairs})
        names = self._submission_student_names(ids)
        return [{
            "id": pair.id,
            "student_a": names.get(pair.submission_a_id,
                                   f"Submission {pair.submission_a_id}"),
            "student_b": names.get(pair.submission_b_id,
                                   f"Submission {pair.submission_b_id}"),
            "local_score": float(pair.local_score),
            "review_decision": pair.review_decision,
        } for pair in pairs if pair.flagged]

    def _similarity_pair_context(self, pair, exam, *, note_value=None, error=None):
        question = Question.find_by_id(pair.question_id)
        submission_a = Submission.find_by_id(pair.submission_a_id)
        submission_b = Submission.find_by_id(pair.submission_b_id)
        names = self._submission_student_names(
            [pair.submission_a_id, pair.submission_b_id])
        if note_value is None:
            note_value = pair.review_note or ""
        return {
            "exam": exam,
            "question": question,
            "pair": pair,
            "submission_a": submission_a,
            "submission_b": submission_b,
            "student_a": names.get(pair.submission_a_id, "Student A"),
            "student_b": names.get(pair.submission_b_id, "Student B"),
            "shared_features": list(pair.shared_features or []),
            "note_value": note_value,
            "error": error,
            "max_comment": MAX_REVIEW_NOTE_CHARS,
        }

    def _submission_student_names(self, submission_ids):
        ids = sorted({int(item) for item in submission_ids if item is not None})
        if not ids:
            return {}
        marks = ", ".join(["%s"] * len(ids))
        rows = get_db().fetch_all(
            f"""SELECT s.id, u.name
                FROM submissions s
                JOIN exam_sessions es ON es.id = s.session_id
                JOIN users u ON u.id = es.student_id
                WHERE s.id IN ({marks})""", tuple(ids))
        return {row["id"]: row["name"] for row in rows}

    @staticmethod
    def _parse_toggle(field_name="enabled"):
        raw = request.form.get(field_name)
        if raw is None and field_name == "enabled":
            raw = request.form.get("similarity_enabled")
        raw = (raw or "").strip().lower()
        if raw in ("1", "true", "on", "yes", "enabled"):
            return True
        if raw in ("0", "false", "off", "no", "disabled"):
            return False
        abort(400)

    # ------------------------------------------------------------------ helpers
    def _owned_homework(self, homework_id):
        homework = HomeworkAssignment.find_by_id(homework_id)
        if homework is None:
            abort(404)
        if homework.teacher_id != self.current_user.id:
            abort(403)
        return homework

    def _owned_exam(self, exam_id):
        exam = Exam.find_by_id(exam_id)
        if exam is None:
            abort(404)
        if not exam.is_owned_by(self.current_user):
            abort(403)
        return exam

    def _owned_submission(self, submission_id):
        submission = Submission.find_by_id(submission_id)
        if submission is None:
            abort(404)
        session = ExamSession.find_by_id(submission.session_id)
        if session is None:
            abort(404)
        exam = Exam.find_by_id(session.exam_id)
        if exam is None:
            abort(404)
        if not exam.is_owned_by(self.current_user):
            abort(403)
        return submission, session, exam

    def _monitor_exam_options(self, current_exam):
        """Exams this user can switch to from the live monitor, labelled with their classes."""
        owner_id = None if self.is_admin else self.current_user.id
        options = []
        seen = set()
        for item in Exam.list_overview(teacher_id=owner_id):
            label = self._monitor_exam_label(item["title"], item.get("classes") or [])
            if self.is_admin and item.get("teacher_name"):
                label += f", {item['teacher_name']}"
            options.append({"id": item["id"], "label": label})
            seen.add(item["id"])
        if current_exam.id not in seen:
            classes = [SchoolClass.find_by_id(class_id)
                       for class_id in current_exam.class_ids()]
            class_rows = [{"name": c.name, "section": c.section}
                          for c in classes if c is not None]
            label = self._monitor_exam_label(current_exam.title, class_rows)
            options.insert(0, {"id": current_exam.id,
                               "label": f"{label} ({current_exam.status})"})
        return options

    @staticmethod
    def _monitor_exam_label(title, classes):
        names = [c["name"] + (f" {c['section']}" if c.get("section") else "")
                 for c in classes]
        return f"{title} – {', '.join(names) if names else 'No class'}"

    @staticmethod
    def _parse_manual_score(raw, max_score):
        if not raw:
            return None, "Enter a manual score."
        try:
            score = Decimal(raw)
        except InvalidOperation:
            return None, "Manual score must be a number."
        if not score.is_finite():
            return None, "Manual score must be a number."
        if score < 0 or score > max_score:
            return None, f"Manual score must be between 0 and {max_score:.2f}."
        return score.quantize(SCORE_STEP, rounding=ROUND_HALF_UP), None

    @staticmethod
    def _review_context(submission, session, exam, *, manual_value=None,
                        comment_value=None, error=None):
        question = Question.find_by_id(submission.question_id)
        student = User.find_by_id(session.student_id)
        override = GradeOverride.find_for_submission(submission.id)
        if manual_value is None:
            manual_value = (f"{float(override.manual_score):.2f}"
                            if override is not None else "")
        if comment_value is None:
            comment_value = override.comment or "" if override is not None else ""
        history_submissions = [{
            "id": item.id,
            "submitted_at": item.submitted_at,
            "status": item.status,
            "auto_score": item.auto_score,
            "is_final": bool(item.is_final),
            "is_current": item.id == submission.id,
        } for item in Submission.list_for_session_question(session.id, submission.question_id)]
        return {
            "exam": exam,
            "session": session,
            "student": student,
            "question": question,
            "submission": submission,
            "override": override,
            "results": _review_results(submission.id),
            "history_submissions": history_submissions,
            "manual_value": manual_value,
            "comment_value": comment_value,
            "error": error,
            "max_comment": MAX_COMMENT,
        }

    def question_bank(self):
        """Every question the teacher wrote: those in their exams and their practice
        questions (#25), each with a preview (statement and sample tests) and the exams
        it can be copied into (the teacher's exams nobody has started yet)."""
        db = get_db()
        rows = db.fetch_all(
            """SELECT q.id, q.title, q.points, q.position, q.source, q.statement,
                      e.id AS exam_id, e.title AS exam_title,
                      (SELECT COUNT(*) FROM test_cases t WHERE t.question_id = q.id) AS test_count,
                      (SELECT COUNT(*) FROM test_cases t
                        WHERE t.question_id = q.id AND t.is_hidden = 1) AS hidden_count
               FROM questions q
               LEFT JOIN exams e ON e.id = q.exam_id
               WHERE e.teacher_id = %s
                  OR (q.exam_id IS NULL AND q.author_id = %s AND q.source = 'teacher')
               ORDER BY e.id IS NULL, e.title, e.id, q.position, q.title, q.id""",
            (self.current_user.id, self.current_user.id))
        samples = {}
        ids = [row["id"] for row in rows]
        if ids:
            marks = ", ".join(["%s"] * len(ids))
            for test in db.fetch_all(
                    f"""SELECT question_id, stdin, expected_stdout FROM test_cases
                        WHERE is_hidden = 0 AND question_id IN ({marks})
                        ORDER BY question_id, position, id""", tuple(ids)):
                samples.setdefault(test["question_id"], []).append(test)
        targets = db.fetch_all(
            """SELECT e.id, e.title FROM exams e
               WHERE e.teacher_id = %s AND e.status IN ('draft', 'published')
                 AND NOT EXISTS (SELECT 1 FROM exam_sessions s WHERE s.exam_id = e.id)
               ORDER BY e.title, e.id""",
            (self.current_user.id,))
        questions = []
        for row in rows:
            points = float(row["points"]) if row["points"] is not None else None
            questions.append({
                "id": row["id"],
                "title": row["title"],
                "statement": row["statement"] or "",
                "samples": samples.get(row["id"], [])[:3],
                "points_text": f"{points:g}" if points is not None else "—",
                "position": row["position"],
                "source": row["source"],
                "exam_id": row["exam_id"],
                "exam_title": row["exam_title"],
                "test_count": row["test_count"],
                "hidden_count": int(row["hidden_count"] or 0),
                "sample_count": int(row["test_count"] or 0) - int(row["hidden_count"] or 0),
            })
        return self.render("teacher/question_bank.html", active_page="question_bank",
                           questions=questions, targets=targets)

    def grading(self):
        """Grading by exam (US-23/24): pick one of your exams, then check each student who
        took it, one whole attempt at a time."""
        exams = get_db().fetch_all(
            """SELECT e.id, e.title, e.status, e.closes_at,
                      COUNT(s.id) AS started,
                      SUM(CASE WHEN s.status <> 'active' THEN 1 ELSE 0 END) AS finished
               FROM exams e
               JOIN exam_sessions s ON s.exam_id = e.id
               WHERE e.teacher_id = %s
               GROUP BY e.id, e.title, e.status, e.closes_at
               ORDER BY finished > 0 DESC, e.closes_at DESC, e.id DESC""",
            (self.current_user.id,))
        exam_options = [{"id": row["id"], "title": row["title"], "status": row["status"],
                         "started": int(row["started"] or 0),
                         "finished": int(row["finished"] or 0)} for row in exams]

        exam = None
        students = []
        totals = {"points": 0, "waiting": 0, "overridden": 0}
        wanted = request.args.get("exam_id", type=int)
        if wanted is not None and wanted not in {item["id"] for item in exam_options}:
            abort(404)
        if exam_options:
            exam = self._owned_exam(wanted if wanted is not None else exam_options[0]["id"])
            matrix = build_results(exam)
            totals["points"] = matrix["total_points"]
            for row in matrix["rows"]:
                if row["session_id"] is None:
                    continue
                cells = row["cells"]
                waiting = sum(1 for cell in cells if cell["submission_id"] is not None
                              and cell["score"] is None)
                students.append({
                    "session_id": row["session_id"],
                    "name": row["name"],
                    "email": row["email"],
                    "in_progress": row["session_status"] == "active",
                    "answered": sum(1 for cell in cells if cell["submission_id"] is not None),
                    "questions": len(cells),
                    "waiting": waiting,
                    "overridden": sum(1 for cell in cells if cell["overridden"]),
                    "total": row["total"],
                })
                totals["waiting"] += waiting
                totals["overridden"] += students[-1]["overridden"]
        return self.render("teacher/grading.html", active_page="grading",
                           exam_options=exam_options, exam=exam, students=students,
                           totals=totals)

    def grade_attempt(self, session_id):
        """One student's whole exam: every question's answer, tests and override form in
        order, with the previous and next student of the same exam one click away."""
        session = ExamSession.find_by_id(session_id)
        if session is None:
            abort(404)
        exam = self._owned_exam(session.exam_id)
        return self.render("teacher/grade_attempt.html", active_page="grading",
                           **self._attempt_context(exam, session))

    def _attempt_context(self, exam, session, errors=None):
        """errors maps a submission id to (manual_value, comment_value, message) after a
        rejected override, so the form shows what the teacher typed."""
        errors = errors or {}
        matrix = build_results(exam)
        taken = [row for row in matrix["rows"] if row["session_id"] is not None]
        index = next((i for i, row in enumerate(taken) if row["session_id"] == session.id), None)
        if index is None:
            abort(404)
        row = taken[index]
        questions = {question.id: question for question in matrix["questions"]}
        items = []
        for cell in row["cells"]:
            question = questions[cell["question_id"]]
            submission = (Submission.find_by_id(cell["submission_id"])
                          if cell["submission_id"] is not None else None)
            override = cell["override"]
            manual_value = (f"{float(override.manual_score):.2f}" if override is not None else "")
            comment_value = (override.comment or "") if override is not None else ""
            error = None
            if submission is not None and submission.id in errors:
                manual_value, comment_value, error = errors[submission.id]
            items.append({
                "question": question,
                "submission": submission,
                "override": override,
                "results": _review_results(submission.id) if submission is not None else [],
                "score_text": (score_text(submission.status, submission.auto_score,
                                          override.manual_score if override is not None else None,
                                          question.points)
                               if submission is not None else "—"),
                "auto_score": cell["auto_score"],
                "overridden": cell["overridden"],
                "manual_value": manual_value,
                "comment_value": comment_value,
                "error": error,
            })
        return {
            "exam": exam,
            "session": session,
            "student": User.find_by_id(session.student_id),
            "items": items,
            "total": row["total"],
            "total_points": matrix["total_points"],
            "position": index + 1,
            "count": len(taken),
            "previous": taken[index - 1] if index > 0 else None,
            "next": taken[index + 1] if index + 1 < len(taken) else None,
            "max_comment": MAX_COMMENT,
        }

    def classes(self):
        """The classes assigned to this teacher, or one class's discussion board (US-34)."""
        class_id = request.args.get("class_id")
        if class_id is not None:
            try:
                class_id = int(class_id)
            except (TypeError, ValueError):
                abort(404)
            school_class = SchoolClass.find_by_id(class_id)
            if school_class is None:
                abort(404)
            if school_class.teacher_id != self.current_user.id:
                abort(403)
            return self.render(
                "teacher/discussion.html", active_page="classes",
                school_class=school_class,
                discussion_classes=[{"id": school_class.id, "name": school_class.name,
                                     "section": school_class.section}])
        classes = [{
            "id": school_class.id,
            "name": school_class.name,
            "section": school_class.section,
            "students": school_class.students(),
        } for school_class in SchoolClass.list_for_teacher(self.current_user.id)]
        return self.render("teacher/classes.html", active_page="classes", classes=classes)

"""Teacher pages: dashboard, live monitor, results/export and submission review/override."""
import csv
import io
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from flask import Response, abort, current_app, request

from app.controllers.base_controller import BaseController
from app.database import get_db
from app.models.exam import Exam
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
from app.services.results import build_results, score_text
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
                        + ["Total"])
        for row in matrix["rows"]:
            writer.writerow(
                [row["name"], row["email"]]
                + ["" if cell["score"] is None else f"{cell['score']:.2f}"
                   for cell in row["cells"]]
                + [f"{row['total']:.2f}"])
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

        if error is not None:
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
                label += f" · {item['teacher_name']}"
            options.append({"id": item["id"], "label": label})
            seen.add(item["id"])
        if current_exam.id not in seen:
            classes = [SchoolClass.find_by_id(class_id)
                       for class_id in current_exam.class_ids()]
            class_rows = [{"name": c.name, "section": c.section}
                          for c in classes if c is not None]
            label = self._monitor_exam_label(current_exam.title, class_rows)
            options.insert(0, {"id": current_exam.id,
                               "label": f"{label} · {current_exam.status}"})
        return options

    @staticmethod
    def _monitor_exam_label(title, classes):
        names = [c["name"] + (f" ({c['section']})" if c.get("section") else "")
                 for c in classes]
        return f"{title} · {', '.join(names) if names else 'No class'}"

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
        """Every question across the teacher's own exams, with its test-case count."""
        rows = get_db().fetch_all(
            """SELECT q.id, q.title, q.points, q.position, q.source,
                      e.id AS exam_id, e.title AS exam_title,
                      (SELECT COUNT(*) FROM test_cases t WHERE t.question_id = q.id) AS test_count
               FROM questions q
               JOIN exams e ON e.id = q.exam_id
               WHERE e.teacher_id = %s
               ORDER BY e.title, e.id, q.position, q.id""",
            (self.current_user.id,))
        questions = []
        for row in rows:
            points = float(row["points"]) if row["points"] is not None else None
            questions.append({
                "id": row["id"],
                "title": row["title"],
                "points_text": f"{points:g}" if points is not None else "—",
                "position": row["position"],
                "source": row["source"],
                "exam_id": row["exam_id"],
                "exam_title": row["exam_title"],
                "test_count": row["test_count"],
            })
        return self.render("teacher/question_bank.html", active_page="question_bank",
                           questions=questions)

    def grading(self):
        """Final submissions for the teacher's exams (newest first)."""
        rows = get_db().fetch_all(
            """SELECT s.id, s.submitted_at, s.status, s.auto_score, s.tests_passed,
                      s.tests_total, q.title AS question_title, q.points,
                      e.title AS exam_title, u.name AS student_name, o.manual_score
               FROM submissions s
               JOIN exam_sessions es ON es.id = s.session_id
               JOIN users u ON u.id = es.student_id
               JOIN questions q ON q.id = s.question_id
               JOIN exams e ON e.id = q.exam_id
               LEFT JOIN grade_overrides o ON o.submission_id = s.id
               WHERE e.teacher_id = %s AND s.is_final = 1
               ORDER BY s.submitted_at DESC, s.id DESC""",
            (self.current_user.id,))
        status_labels = {"queued": "Grading in progress", "running": "Grading in progress",
                         "graded": "Graded", "error": "Grading failed"}
        submissions = []
        for row in rows:
            submissions.append({
                "id": row["id"],
                "student": row["student_name"],
                "exam": row["exam_title"],
                "question": row["question_title"],
                "submitted_at": (row["submitted_at"].strftime("%Y-%m-%d %H:%M")
                                 if hasattr(row["submitted_at"], "strftime")
                                 else str(row["submitted_at"] or "")),
                "status_label": status_labels.get(row["status"], row["status"]),
                "score_text": score_text(row["status"], row["auto_score"],
                                         row["manual_score"], row["points"]),
                "overridden": row["manual_score"] is not None,
            })
        return self.render("teacher/grading.html", active_page="grading",
                           submissions=submissions)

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

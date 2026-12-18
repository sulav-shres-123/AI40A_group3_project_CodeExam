"""Teacher pages: dashboard, live monitor, results/export and submission review/override."""
import csv
import io
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from flask import Response, abort

from app.controllers.base_controller import BaseController
from app.models.exam import Exam
from app.models.exam_session import ExamSession
from app.models.grade_override import GradeOverride
from app.models.question import Question
from app.models.submission import Submission
from app.models.submission_result import SubmissionResult
from app.models.user import User
from app.services import clock
from app.services.results import build_results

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


class TeacherController(BaseController):
    def dashboard(self):
        return self.render("teacher/dashboard.html", extension_page=False)

    def dashboard_extension(self):
        return self.render("teacher/dashboard.html", extension_page=True)

    def exam_monitor(self, exam_id):
        """Live progress and integrity signals for one exam (US-27)."""
        exam = self._owned_exam(exam_id)
        return self.render("teacher/live_monitor.html", exam=exam)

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
        return {
            "exam": exam,
            "session": session,
            "student": student,
            "question": question,
            "submission": submission,
            "override": override,
            "results": SubmissionResult.for_submission(submission.id),
            "manual_value": manual_value,
            "comment_value": comment_value,
            "error": error,
            "max_comment": MAX_COMMENT,
        }

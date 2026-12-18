"""Teacher pages: dashboard (exams are saved to MySQL, US-02), question bank request, grading
list, own classes and the live exam monitor (US-27)."""
from flask import abort

from app.controllers.base_controller import BaseController
from app.database import get_db
from app.models.exam import Exam
from app.models.school_class import SchoolClass
from app.models.user import User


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
        exam = Exam.find_by_id(exam_id)
        if exam is None:
            abort(404)
        if not exam.is_owned_by(self.current_user):
            abort(403)
        monitor_exams = self._monitor_exam_options(exam)
        if self.current_user.role == "admin":
            nav = {"users": len(User.list_all()), "classes": len(SchoolClass.list_all())}
            return self.render("admin/live_monitor.html", exam=exam,
                               monitor_exams=monitor_exams,
                               active_page="monitor", nav=nav)
        return self.render("teacher/live_monitor.html", exam=exam,
                           monitor_exams=monitor_exams,
                           active_page="monitor")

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
                      e.title AS exam_title, u.name AS student_name
               FROM submissions s
               JOIN exam_sessions es ON es.id = s.session_id
               JOIN users u ON u.id = es.student_id
               JOIN questions q ON q.id = s.question_id
               JOIN exams e ON e.id = q.exam_id
               WHERE e.teacher_id = %s AND s.is_final = 1
               ORDER BY s.submitted_at DESC, s.id DESC""",
            (self.current_user.id,))
        status_labels = {"queued": "Grading in progress", "running": "Grading in progress",
                         "graded": "Graded", "error": "Grading failed"}
        submissions = []
        for row in rows:
            points = float(row["points"] or 0)
            score_text = "—"
            if row["status"] == "graded" and row["auto_score"] is not None:
                score_text = f"{float(row['auto_score']):g} / {points:g}"
            submissions.append({
                "id": row["id"],
                "student": row["student_name"],
                "exam": row["exam_title"],
                "question": row["question_title"],
                "submitted_at": (row["submitted_at"].strftime("%Y-%m-%d %H:%M")
                                 if hasattr(row["submitted_at"], "strftime")
                                 else str(row["submitted_at"] or "")),
                "status_label": status_labels.get(row["status"], row["status"]),
                "score_text": score_text,
            })
        return self.render("teacher/grading.html", active_page="grading",
                           submissions=submissions)

    def classes(self):
        """The classes assigned to this teacher, each with its student roster."""
        classes = [{
            "id": school_class.id,
            "name": school_class.name,
            "section": school_class.section,
            "students": school_class.students(),
        } for school_class in SchoolClass.list_for_teacher(self.current_user.id)]
        return self.render("teacher/classes.html", active_page="classes", classes=classes)

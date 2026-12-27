"""Results table, submission review, manual override and CSV export (teacher + admin)."""
import csv
import io
import re
from datetime import datetime, timedelta
from decimal import Decimal

from app.models.exam import Exam
from app.models.exam_session import ExamSession
from app.models.grade_override import GradeOverride
from app.models.question import Question
from app.models.school_class import SchoolClass
from app.models.submission import Submission
from app.models.submission_result import SubmissionResult
from app.models.test_case import TestCase as CaseRow
from app.models.user import User
from app.services import sandbox
from app.services.results import score_text
from tests.conftest import ADMIN, STUDENT, TEACHER

NOW = datetime(2026, 12, 17, 10, 30)
EXAM_DATE = "2026-12-17"
START = datetime(2026, 12, 17, 9, 0)
DEADLINE = START + timedelta(minutes=60)


def set_now(monkeypatch, moment=NOW):
    monkeypatch.setattr("app.services.clock.now", lambda: moment)


def create_students(app, count, start=1):
    """Named students so name sorting and CSV rows are easy to assert."""
    ids = []
    with app.app_context():
        for number in range(start, start + count):
            user = User.create(f"Student {number:02d}", f"student{number:02d}@test.local",
                               "extra-pass-1", "student")
            ids.append(user.id)
    return ids


def seed_exam(app, teacher_id, student_ids, *, title="Data Structures Midterm",
              question_count=3, auto_score=Decimal("5.00"), overrides=None,
              with_test_result=False, section="A"):
    """Published exam assigned to all `student_ids`, every question graded at auto_score.

    overrides: {(student_index, question_index): manual_score}
    """
    overrides = overrides or {}
    with app.app_context():
        exam = Exam.create(teacher_id, title, 60, opens_at=START, closes_at=DEADLINE,
                           status="published")
        questions = [
            Question.create(exam.id, teacher_id, f"Question {number}",
                            "Solve it.", "print(1)", points=10)
            for number in range(1, question_count + 1)
        ]
        school_class = SchoolClass.create("CS200", section, teacher_id)
        for student_id in student_ids:
            school_class.add_student(student_id)
        exam.set_classes([school_class.id])

        submissions = {}
        for student_index, student_id in enumerate(student_ids):
            session = ExamSession.create(exam.id, student_id, START, DEADLINE)
            session.save(status="submitted", submitted_at=NOW)
            for question_index, question in enumerate(questions):
                submission = Submission.create(
                    session.id, question.id, f"print({student_index + question_index})", NOW)
                submission.save(status="graded", auto_score=auto_score,
                                tests_passed=2, tests_total=3, graded_at=NOW)
                submissions[(student_index, question_index)] = submission
        if with_test_result:
            first = submissions[(0, 0)]
            case = CaseRow.create(first.question_id, "in", "out", is_hidden=False)
            SubmissionResult.create(
                first.id, case, 1,
                sandbox.TestRunResult(case.id, sandbox.ACCEPTED, "out", "", 5, 1000, None))

        for (student_index, question_index), manual_score in overrides.items():
            submission = submissions[(student_index, question_index)]
            GradeOverride.save_for(submission.id, teacher_id, manual_score,
                                   "Rechecked by teacher", when=NOW)
        return {
            "exam": exam.id,
            "questions": [question.id for question in questions],
            "class_id": school_class.id,
            "submissions": submissions,
        }


def email_of(app, user_id):
    with app.app_context():
        return User.find_by_id(user_id).email


def login_extra(client, app, user_id, password="extra-pass-1"):
    client.post("/login", data={"email": email_of(app, user_id), "password": password})


def csv_rows(response):
    return list(csv.reader(io.StringIO(response.get_data(as_text=True))))


def results_url(exam_id):
    return f"/teacher/exams/{exam_id}/results"


def export_url(exam_id):
    return f"/teacher/exams/{exam_id}/export.csv"


def review_url(submission_id):
    return f"/teacher/submissions/{submission_id}"


def override_url(submission_id):
    return f"/teacher/submissions/{submission_id}/override"


# ---------- acceptance: 30 students, 3 questions, overrides, results table + CSV ----------

def test_results_table_and_csv_export_for_30_students_with_overrides(
        app, client, login, user_id, monkeypatch):
    set_now(monkeypatch)
    teacher = user_id(TEACHER)
    students = create_students(app, 30)
    overrides = {
        (0, 0): Decimal("9.00"),      # Student 01 Q1 override
        (1, 1): Decimal("2.50"),      # Student 02 Q2 override
        (29, 2): Decimal("0.00"),     # Student 30 Q3 override, a real zero
    }
    world = seed_exam(app, teacher, students, overrides=overrides,
                      with_test_result=True)
    exam_id = world["exam"]

    login(TEACHER)
    response = client.get(results_url(exam_id))
    assert response.status_code == 200
    page = response.get_data(as_text=True)

    # One row per student, one column per question plus a total.
    assert len(re.findall(r'<tr class="result-row"', page)) == 30
    for number in range(1, 4):
        assert f"Q{number}" in page
    assert "Student 01" in page and "Student 30" in page
    assert "Total" in page

    # Overridden scores are visibly marked, and original auto scores remain visible.
    tbody = page.split('id="resultsRows"', 1)[1].split("</tbody>", 1)[0]
    assert tbody.count('class="score-cell is-overridden"') == 3
    assert tbody.count('<span class="override-badge">Overridden</span>') == 3
    assert "auto 5" in tbody
    assert 'data-overridden="true"' in tbody

    # Table offers sorting by name and by total.
    assert 'data-sort="name"' in page
    assert 'data-sort="total"' in page
    assert 'data-name="Student 01"' in page
    assert 'data-total="19.00"' in page
    assert "results.js" in page
    js = client.get("/static/js/results.js").get_data(as_text=True)
    for token in ("data-sort", "dataset.total", "dataset.name", "localeCompare",
                  "aria-sort", "appendChild"):
        assert token in js

    # A teacher checks a whole attempt: a score opens that student's answers at that question.
    first = world["submissions"][(0, 0)]
    first_submission = first.id
    assert f'href="/teacher/grading/sessions/{first.session_id}#q1"' in page
    assert f'href="{review_url(first_submission)}"' not in page
    review = client.get(review_url(first_submission))
    assert review.status_code == 200
    review_page = review.get_data(as_text=True)
    assert "Submission review" in review_page
    assert "print(0)" in review_page
    assert "Accepted" in review_page
    assert "9.00" in review_page
    assert "Overridden" in review_page

    # Export CSV: named with exam title + server date, override scores and totals.
    export = client.get(export_url(exam_id))
    assert export.status_code == 200
    assert export.headers["Content-Type"].startswith("text/csv")
    disposition = export.headers["Content-Disposition"]
    assert disposition.startswith("attachment;")
    assert "Data Structures Midterm" in disposition
    assert EXAM_DATE in disposition
    assert disposition.endswith('.csv"')

    rows = csv_rows(export)
    assert rows[0] == ["Name", "Email", "Q1", "Q2", "Q3", "Total", "Status", "Overridden"]
    assert len(rows) == 31
    by_email = {row[1]: row for row in rows[1:]}
    assert by_email["student01@test.local"][2:6] == ["9.00", "5.00", "5.00", "19.00"]
    assert by_email["student02@test.local"][2:6] == ["5.00", "2.50", "5.00", "12.50"]
    assert by_email["student03@test.local"][2:6] == ["5.00", "5.00", "5.00", "15.00"]
    assert by_email["student30@test.local"][2:6] == ["5.00", "5.00", "0.00", "10.00"]
    assert by_email["student30@test.local"][7] == "Q3"   # the override is marked
    assert by_email["student03@test.local"][7] == ""


# ---------- access: exam's teacher and admins only ----------

def test_results_and_export_access_is_owner_teacher_and_admins_only(
        app, client, login, user_id, make_user):
    teacher = user_id(TEACHER)
    student_ids = create_students(app, 2)
    world = seed_exam(app, teacher, student_ids)
    submission_id = world["submissions"][(0, 0)].id
    other_teacher = make_user("teacher")
    exam_id = world["exam"]

    for url in (results_url(exam_id), export_url(exam_id), review_url(submission_id)):
        anonymous = client.get(url)
        assert anonymous.status_code == 302
        assert "/login" in anonymous.headers["Location"]

    login(STUDENT)
    assert client.get(results_url(exam_id)).status_code == 403
    assert client.get(export_url(exam_id)).status_code == 403
    assert client.get(review_url(submission_id)).status_code == 403
    assert client.post(override_url(submission_id),
                       data={"manual_score": "9"}).status_code == 403
    client.post("/logout")

    login_extra(client, app, other_teacher)
    assert client.get(results_url(exam_id)).status_code == 403
    assert client.get(export_url(exam_id)).status_code == 403
    assert client.get(review_url(submission_id)).status_code == 403
    assert client.post(override_url(submission_id),
                       data={"manual_score": "9"}).status_code == 403
    client.post("/logout")

    login(TEACHER)
    assert client.get(results_url(exam_id)).status_code == 200
    assert client.get(export_url(exam_id)).status_code == 200
    assert client.get(review_url(submission_id)).status_code == 200
    assert client.get(results_url(999999)).status_code == 404
    assert client.get(export_url(999999)).status_code == 404
    assert client.get(review_url(999999)).status_code == 404
    client.post("/logout")

    login(ADMIN)
    assert client.get(results_url(exam_id)).status_code == 200
    assert client.get(export_url(exam_id)).status_code == 200
    assert client.get(review_url(submission_id)).status_code == 200


# ---------- override from the review page ----------

def test_teacher_overrides_score_without_changing_auto_score(
        app, client, login, user_id, audit_rows, monkeypatch):
    set_now(monkeypatch)
    teacher = user_id(TEACHER)
    student_ids = create_students(app, 1)
    world = seed_exam(app, teacher, student_ids)
    submission_id = world["submissions"][(0, 0)].id
    exam_id = world["exam"]

    login(TEACHER)
    page = client.get(review_url(submission_id)).get_data(as_text=True)
    assert 'name="manual_score"' in page
    assert 'name="comment"' in page
    assert 'name="csrf_token"' in page
    assert f'action="{override_url(submission_id)}"' in page

    saved = client.post(override_url(submission_id),
                        data={"manual_score": "8.5", "comment": "Partial credit"})
    assert saved.status_code == 302
    assert saved.headers["Location"].endswith(review_url(submission_id))

    page = client.get(review_url(submission_id)).get_data(as_text=True)
    assert "Score override saved." in page
    assert "8.50" in page
    assert "Partial credit" in page
    assert "Overridden" in page

    with app.app_context():
        submission = Submission.find_by_id(submission_id)
        assert float(submission.auto_score) == 5.00       # auto score is untouched
        override = GradeOverride.find_for_submission(submission_id)
        assert float(override.manual_score) == 8.50
        assert override.comment == "Partial credit"
        assert override.teacher_id == teacher

    audits = [row for row in audit_rows() if row["action"] == "grade_override"]
    assert len(audits) == 1
    assert audits[0]["actor_id"] == teacher
    assert (audits[0]["target_type"], audits[0]["target_id"]) == ("submission", submission_id)
    assert audits[0]["details"]["manual_score"] == 8.5
    assert audits[0]["details"]["auto_score"] == 5.0

    # The results table marks it and CSV uses the override in score and total.
    results = client.get(results_url(exam_id)).get_data(as_text=True)
    assert 'class="score-cell is-overridden"' in results
    assert "8.5" in results and "auto 5" in results
    rows = csv_rows(client.get(export_url(exam_id)))
    assert rows[1][2:] == ["8.50", "5.00", "5.00", "18.50", "Submitted", "Q1"]

    # A second override updates the same row instead of duplicating it.
    client.post(override_url(submission_id),
                data={"manual_score": "9.25", "comment": "Updated review"})
    with app.app_context():
        assert GradeOverride.count_where(submission_id=submission_id) == 1
        assert float(GradeOverride.find_for_submission(submission_id).manual_score) == 9.25
    rows = csv_rows(client.get(export_url(exam_id)))
    assert rows[1][2:] == ["9.25", "5.00", "5.00", "19.25", "Submitted", "Q1"]


def test_override_form_rejects_invalid_scores_without_touching_data(
        app, client, login, user_id):
    teacher = user_id(TEACHER)
    world = seed_exam(app, teacher, create_students(app, 1))
    submission_id = world["submissions"][(0, 0)].id

    login(TEACHER)
    invalid = [
        {"manual_score": ""},
        {"manual_score": "abc"},
        {"manual_score": "-1"},
        {"manual_score": "10.01"},
        {"manual_score": "9", "comment": "x" * 2001},
    ]
    for payload in invalid:
        response = client.post(override_url(submission_id), data=payload)
        assert response.status_code == 400
        assert "Submission review" in response.get_data(as_text=True)

    with app.app_context():
        assert GradeOverride.count_where(submission_id=submission_id) == 0
        assert float(Submission.find_by_id(submission_id).auto_score) == 5.00


def test_results_include_not_started_students_and_link_scores_to_the_attempt(
        app, client, login, user_id):
    teacher = user_id(TEACHER)
    started, not_started = create_students(app, 2)
    world = seed_exam(app, teacher, [started])
    with app.app_context():
        school_class = SchoolClass.find_by_id(world["class_id"])
        school_class.add_student(not_started)
        # Same student assigned through a second class still appears once.
        second_class = SchoolClass.create("CS200", "B", teacher)
        second_class.add_student(started)
        Exam.find_by_id(world["exam"]).set_classes([world["class_id"], second_class.id])

    login(TEACHER)
    page = client.get(results_url(world["exam"])).get_data(as_text=True)
    assert len(re.findall(r'<tr class="result-row"', page)) == 2
    assert "Student 01" in page and "Student 02" in page
    assert "student02@test.local" in page
    session_id = world["submissions"][(0, 0)].session_id
    assert f'href="/teacher/grading/sessions/{session_id}#q1"' in page   # the score
    assert f'href="/teacher/grading/sessions/{session_id}"' in page       # the name
    rows = csv_rows(client.get(export_url(world["exam"])))
    by_email = {row[1]: row for row in rows[1:]}
    assert by_email["student02@test.local"][2:] == ["", "", "", "", "Not started", ""]


def test_teacher_dashboard_links_to_results(client, login):
    login(TEACHER)
    dashboard = client.get("/teacher/dashboard").get_data(as_text=True)
    assert 'id="navMonitor"' in dashboard
    js = client.get("/static/js/teacher_dashboard.js").get_data(as_text=True)
    assert "/results" in js
    assert "/teacher/exams/" in js


# ---------- the score lists show the override too ----------

def test_score_lists_show_the_override_and_not_the_automatic_score(app, client, login, user_id):
    world = seed_exam(app, user_id(TEACHER), [user_id(STUDENT)], question_count=2,
                      overrides={(0, 0): Decimal("9.00")})
    assert world["submissions"]

    # the student sees one score for the whole exam: the override (9) plus the automatic 5
    login(STUDENT)
    page = client.get("/student/submissions").get_data(as_text=True)
    assert "14 / 20" in page
    assert "9 / 10" not in page and "5 / 10" not in page     # no per-question marks
    assert page.count("set by your teacher") == 1
    assert "Rechecked by teacher" not in page

    # the teacher's grading list totals the override; the student's attempt shows both scores
    login(TEACHER)
    listing = client.get("/teacher/grading").get_data(as_text=True)
    assert "14 / 20" in listing
    assert "1 overridden" in listing
    session_id = world["submissions"][(0, 0)].session_id
    attempt = client.get(f"/teacher/grading/sessions/{session_id}").get_data(as_text=True)
    assert "9 / 10" in attempt
    assert "5 / 10" in attempt
    assert attempt.count("Overridden, auto 5") == 1


def test_the_student_sees_waiting_until_every_answer_of_the_exam_is_graded(
        app, client, login, user_id):
    world = seed_exam(app, user_id(TEACHER), [user_id(STUDENT)], question_count=2)
    with app.app_context():
        Submission.find_by_id(world["submissions"][(0, 1)].id).save(status="queued",
                                                                    auto_score=None)
    login(STUDENT)
    page = client.get("/student/submissions").get_data(as_text=True)
    assert "Data Structures Midterm" in page
    assert "Waiting" in page and "Grading in progress" in page
    assert "5 / 20" not in page and "0 / 20" not in page      # never a partial or zero total


def test_score_text_never_turns_an_ungraded_answer_into_zero():
    assert score_text("error", None, None, 10) == "—"
    assert score_text("queued", None, None, 10) == "—"
    assert score_text("graded", Decimal("0"), None, 10) == "0 / 10"
    assert score_text("error", None, Decimal("7.5"), 10) == "7.5 / 10"
    assert score_text("graded", Decimal("5"), Decimal("0"), 10) == "0 / 10"


# ---------- the student's own result page for one exam (#1, #51, #60, #61) ----------

def test_the_student_result_page_shows_the_total_tests_and_teacher_comment(
        app, client, login, user_id):
    world = seed_exam(app, user_id(TEACHER), [user_id(STUDENT)], question_count=2,
                      overrides={(0, 0): Decimal("9.00")}, with_test_result=True)
    first = world["submissions"][(0, 0)]
    with app.app_context():
        Submission.find_by_id(first.id).save(code="print('<b>hi</b>')")
        hidden = CaseRow.create(first.question_id, "secret-in", "secret-out", is_hidden=True)
        SubmissionResult.create(
            first.id, hidden, 2,
            sandbox.TestRunResult(hidden.id, sandbox.WRONG_ANSWER, "secret-stdout", "", 7,
                                  1000, None))

    login(STUDENT)
    listing = client.get("/student/submissions").get_data(as_text=True)
    assert f'href="/student/exams/{world["exam"]}/result"' in listing
    assert "with feedback from your teacher" in listing

    page = client.get(f"/student/exams/{world['exam']}/result").get_data(as_text=True)
    assert "14 / 20" in page                               # the whole exam only
    assert "9 / 10" not in page and "5 / 10" not in page
    assert "Rechecked by teacher" in page                  # the override comment (#1)
    assert "2 of 3 tests passed" in page
    assert "Hidden" in page and "Wrong Answer" in page
    assert "secret-in" not in page and "secret-out" not in page
    assert "secret-stdout" not in page                     # hidden data never sent
    assert "print(&#39;&lt;b&gt;hi&lt;/b&gt;&#39;)" in page    # code is escaped
    assert "<b>hi</b>" not in page


def test_starter_code_is_not_counted_as_an_answer(app, client, login, user_id):
    # student 0's answer to question 2 is print(1), the starter code
    world = seed_exam(app, user_id(TEACHER), [user_id(STUDENT)], question_count=2)
    login(STUDENT)
    listing = client.get("/student/submissions").get_data(as_text=True)
    assert "1 answer submitted" in listing
    page = client.get(f"/student/exams/{world['exam']}/result").get_data(as_text=True)
    assert "left the starter code unchanged" in page


def test_an_auto_submitted_exam_says_time_ran_out(app, client, login, user_id):
    world = seed_exam(app, user_id(TEACHER), [user_id(STUDENT)], question_count=1)
    with app.app_context():
        Submission.find_by_id(world["submissions"][(0, 0)].id).save(auto_submitted=1)
    login(STUDENT)
    assert "Time ran out" in client.get("/student/submissions").get_data(as_text=True)
    page = client.get(f"/student/exams/{world['exam']}/result").get_data(as_text=True)
    assert "Submitted when time ran out" in page
    login(TEACHER)
    assert "Time ran out" in client.get(results_url(world["exam"])).get_data(as_text=True)


def test_the_result_page_needs_a_finished_session_of_your_own(app, client, login, user_id):
    world = seed_exam(app, user_id(TEACHER), [user_id(STUDENT)], question_count=1)
    other = seed_exam(app, user_id(TEACHER), [], title="Not mine", section="B")
    login(STUDENT)
    response = client.get(f"/student/exams/{other['exam']}/result")
    assert response.status_code == 302
    assert response.headers["Location"].endswith(f"/student/exams/{other['exam']}/instructions")
    assert client.get("/student/exams/999999/result").status_code == 404
    login(TEACHER)
    assert client.get(f"/student/exams/{world['exam']}/result").status_code in (302, 403)

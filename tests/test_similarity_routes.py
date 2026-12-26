"""Teacher routes for local token similarity: visibility, toggles, refresh and review."""
from datetime import datetime, timedelta
from decimal import Decimal

from app.database import get_db
from app.models.audit_log import AuditLog
from app.models.exam import Exam
from app.models.exam_session import ExamSession
from app.models.grade_override import GradeOverride
from app.models.question import Question
from app.models.similarity_pair import SimilarityPair
from app.models.submission import Submission
from app.models.user import User
from tests.conftest import ADMIN, STUDENT, TEACHER

NOW = datetime(2026, 12, 20, 10, 0)

CODE_ONE = (
    "def solve(values):\n"
    "    total = 0\n"
    "    for value in values:\n"
    "        total += value\n"
    "    return total\n"
)
CODE_TWO = CODE_ONE.replace("values", "items").replace("value", "item")
CODE_THREE = (
    "def different(numbers):\n"
    "    return sum(numbers) * 2\n"
)
XSS_CODE = (
    "def solve(values):\n"
    "    # <script>alert('xss')</script> shared suspicious comment\n"
    "    total = 0\n"
    "    for value in values:\n"
    "        total += value\n"
    "    return total\n"
)


def seed_world(app, user_id, make_user, *, exam_on=True, opt_in=(True, False),
               student_count=2, auto_score=Decimal("7.50")):
    teacher = user_id(TEACHER)
    students = [user_id(STUDENT)]
    students += [make_user("student") for _ in range(max(0, student_count - 1))]
    with app.app_context():
        exam = Exam.create(teacher, "Algorithms Final", 60, status="published")
        if exam_on:
            exam = exam.set_similarity_enabled(True)
        questions = []
        for index, enabled in enumerate(opt_in):
            question = Question.create(
                exam.id, teacher, f"Question {index + 1}", "Return the sum.",
                points=10, position=index + 1)
            if enabled:
                question = question.set_similarity_enabled(True)
            questions.append(question)
        submissions = {}
        for student_index, student_id in enumerate(students):
            session = ExamSession.create(
                exam.id, student_id, NOW, NOW + timedelta(hours=1))
            session.save(status="submitted", submitted_at=NOW)
            code = CODE_ONE if student_index == 0 else (
                CODE_TWO if student_index == 1 else CODE_THREE)
            for question_index, question in enumerate(questions):
                submission = Submission.create_queued(
                    session.id, question.id, code)
                submission.save(status="graded", auto_score=auto_score,
                                tests_passed=1, tests_total=1, graded_at=NOW)
                submissions[(student_index, question_index)] = submission.id
        return {
            "teacher": teacher,
            "students": students,
            "exam": exam.id,
            "questions": [question.id for question in questions],
            "submissions": submissions,
        }


def similarity_url(exam_id):
    return f"/teacher/exams/{exam_id}/similarity"


def toggle_url(exam_id):
    return f"/teacher/exams/{exam_id}/similarity/toggle"


def refresh_url(exam_id):
    return f"/teacher/exams/{exam_id}/similarity/refresh"


def question_toggle_url(exam_id, question_id):
    return f"/teacher/exams/{exam_id}/similarity/questions/{question_id}"


def pair_url(pair_id):
    return f"/teacher/similarity-pairs/{pair_id}"


def review_url(pair_id):
    return f"/teacher/similarity-pairs/{pair_id}/review"


def login_extra(client, app, user_id):
    with app.app_context():
        email = User.find_by_id(user_id).email
    return client.post("/login", data={"email": email, "password": "extra-pass-1"})


def first_pair(app, client, login, world):
    login(TEACHER)
    assert client.get(similarity_url(world["exam"])).status_code == 200
    with app.app_context():
        pairs = SimilarityPair.list_for_question(world["questions"][0])
    assert pairs
    return pairs[0].id


# ---------- access ----------

def test_anonymous_is_redirected_to_login_for_every_similarity_route(app, client):
    for url in ("/teacher/exams/1/similarity", "/teacher/similarity-pairs/1"):
        response = client.get(url)
        assert response.status_code == 302
        assert "/login" in response.headers["Location"]
    for url in ("/teacher/exams/1/similarity/toggle",
                "/teacher/exams/1/similarity/refresh",
                "/teacher/exams/1/similarity/questions/1",
                "/teacher/similarity-pairs/1/review"):
        response = client.post(url, data={})
        assert response.status_code == 302
        assert "/login" in response.headers["Location"]


def test_students_cannot_open_similarity_routes(app, client, login, user_id, make_user):
    world = seed_world(app, user_id, make_user)
    pair_id = first_pair(app, client, login, world)
    client.post("/logout")
    login(STUDENT)
    for url in (similarity_url(world["exam"]), pair_url(pair_id)):
        assert client.get(url).status_code == 403
    assert client.post(toggle_url(world["exam"]), data={"enabled": "1"}).status_code == 403
    assert client.post(refresh_url(world["exam"]), data={}).status_code == 403
    assert client.post(question_toggle_url(world["exam"], world["questions"][0]),
                       data={"enabled": "1"}).status_code == 403
    assert client.post(review_url(pair_id),
                       data={"decision": "dismissed"}).status_code == 403


def test_other_teacher_gets_403_but_owner_and_admin_are_allowed(
        app, client, login, user_id, make_user):
    world = seed_world(app, user_id, make_user)
    pair_id = first_pair(app, client, login, world)
    client.post("/logout")
    other_teacher = make_user("teacher")
    login_extra(client, app, other_teacher)
    for url in (similarity_url(world["exam"]), pair_url(pair_id)):
        assert client.get(url).status_code == 403
    assert client.post(toggle_url(world["exam"]), data={"enabled": "0"}).status_code == 403
    assert client.post(refresh_url(world["exam"]), data={}).status_code == 403
    assert client.post(question_toggle_url(world["exam"], world["questions"][0]),
                       data={"enabled": "0"}).status_code == 403
    assert client.post(review_url(pair_id),
                       data={"decision": "dismissed"}).status_code == 403

    client.post("/logout")
    login(TEACHER)
    assert client.get(similarity_url(world["exam"])).status_code == 200
    assert client.get(pair_url(pair_id)).status_code == 200
    client.post("/logout")
    login(ADMIN)
    assert client.get(similarity_url(world["exam"])).status_code == 200
    assert client.get(pair_url(pair_id)).status_code == 200


# ---------- Off state and toggles ----------

def test_off_state_screen_is_viewable_with_enable_control_and_no_results(
        app, client, login, user_id, make_user):
    world = seed_world(app, user_id, make_user, exam_on=False, opt_in=(True,))
    login(TEACHER)
    response = client.get(similarity_url(world["exam"]))
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "Token similarity detection: Off for this exam" in page
    assert "Enable" in page
    assert 'id="enableSimilarity"' in page
    assert "No code is being analysed while the feature is off" in page
    assert "privacy" in page.lower()
    assert "Disable" not in page
    assert "Refresh analysis" not in page
    assert "questionStatus" not in page
    assert "Open pair" not in page
    assert "name=\"csrf_token\"" in page
    with app.app_context():
        assert SimilarityPair.count_where(exam_id=world["exam"]) == 0


def test_exam_toggle_validates_changes_state_audits_and_controls_questions(
        app, client, login, user_id, make_user):
    world = seed_world(app, user_id, make_user, exam_on=False,
                       opt_in=(True, False), student_count=2)
    login(TEACHER)

    invalid = client.post(toggle_url(world["exam"]), data={"enabled": "maybe"})
    assert invalid.status_code == 400
    with app.app_context():
        assert Exam.find_by_id(world["exam"]).similarity_enabled is False
        assert AuditLog.count_where(action="similarity_toggle") == 0

    response = client.post(toggle_url(world["exam"]), data={"enabled": "1"})
    assert response.status_code == 302
    assert response.headers["Location"].endswith(similarity_url(world["exam"]))
    with app.app_context():
        assert Exam.find_by_id(world["exam"]).similarity_enabled is True
        assert SimilarityPair.count_where(question_id=world["questions"][0]) > 0
        assert SimilarityPair.count_where(question_id=world["questions"][1]) == 0
        row = AuditLog.list_recent(1)[0]
        assert row.action == "similarity_toggle"
        assert row.target_type == "exam"
        assert row.target_id == world["exam"]
        assert row.details == {"old_enabled": False, "new_enabled": True}
        pair_id = SimilarityPair.list_for_question(world["questions"][0])[0].id

    page = client.get(similarity_url(world["exam"])).get_data(as_text=True)
    assert "Token similarity detection: On for this exam" in page
    assert "Done" in page
    assert "Not opted in" in page
    assert pair_url(pair_id) in page
    assert "Refresh analysis" in page

    opted_out = client.post(
        question_toggle_url(world["exam"], world["questions"][0]),
        data={"enabled": "0"})
    assert opted_out.status_code == 302
    with app.app_context():
        assert Question.find_by_id(world["questions"][0]).similarity_enabled is False
        assert SimilarityPair.find_by_id(pair_id) is not None
        row = AuditLog.list_recent(1)[0]
        assert row.action == "similarity_question_toggle"
        assert row.target_id == world["questions"][0]
        assert row.details == {"exam_id": world["exam"], "old_enabled": True,
                               "new_enabled": False}

    hidden_page = client.get(similarity_url(world["exam"])).get_data(as_text=True)
    assert pair_url(pair_id) not in hidden_page
    assert "Not opted in" in hidden_page

    opted_in = client.post(
        question_toggle_url(world["exam"], world["questions"][0]),
        data={"enabled": "1"})
    assert opted_in.status_code == 302
    with app.app_context():
        assert Question.find_by_id(world["questions"][0]).similarity_enabled is True
        assert [pair.id for pair in SimilarityPair.list_for_question(
            world["questions"][0])] == [pair_id]

    disabled = client.post(toggle_url(world["exam"]), data={"enabled": "0"})
    assert disabled.status_code == 302
    with app.app_context():
        assert Exam.find_by_id(world["exam"]).similarity_enabled is False
        assert SimilarityPair.find_by_id(pair_id) is not None
        row = AuditLog.list_recent(1)[0]
        assert row.details == {"old_enabled": True, "new_enabled": False}

    off_page = client.get(similarity_url(world["exam"])).get_data(as_text=True)
    assert pair_url(pair_id) not in off_page
    assert "Open pair" not in off_page
    assert client.post(refresh_url(world["exam"]), data={}).status_code == 403
    assert client.post(question_toggle_url(world["exam"], world["questions"][0]),
                       data={"enabled": "0"}).status_code == 403
    pair_response = client.get(pair_url(pair_id))
    assert pair_response.status_code == 302
    assert similarity_url(world["exam"]) in pair_response.headers["Location"]
    assert client.post(review_url(pair_id),
                       data={"decision": "dismissed"}).status_code == 403


def test_question_toggle_requires_on_exam_ownership_and_belonging_question(
        app, client, login, user_id, make_user):
    off_world = seed_world(app, user_id, make_user, exam_on=False, opt_in=(False,))
    on_world = seed_world(app, user_id, make_user, exam_on=True, opt_in=(False,))
    login(TEACHER)
    assert client.post(
        question_toggle_url(off_world["exam"], off_world["questions"][0]),
        data={"enabled": "1"}).status_code == 403
    assert client.post(
        question_toggle_url(on_world["exam"], off_world["questions"][0]),
        data={"enabled": "1"}).status_code == 404
    assert client.post(
        question_toggle_url(on_world["exam"], 999999),
        data={"enabled": "1"}).status_code == 404
    invalid = client.post(
        question_toggle_url(on_world["exam"], on_world["questions"][0]),
        data={"enabled": "perhaps"})
    assert invalid.status_code == 400
    with app.app_context():
        assert Question.find_by_id(
            on_world["questions"][0]).similarity_enabled is False
        assert AuditLog.count_where(action="similarity_question_toggle") == 0


# ---------- refresh and snapshot reuse ----------

def test_refresh_recomputes_only_changed_snapshots_and_audits_opted_in_questions(
        app, client, login, user_id, make_user):
    world = seed_world(app, user_id, make_user, opt_in=(True, False))
    pair_id = first_pair(app, client, login, world)

    saved = client.post(review_url(pair_id), data={
        "decision": "dismissed", "note": "Common solution."})
    assert saved.status_code == 302

    response = client.post(refresh_url(world["exam"]), data={})
    assert response.status_code == 302
    assert response.headers["Location"].endswith(similarity_url(world["exam"]))
    with app.app_context():
        pair = SimilarityPair.find_by_id(pair_id)
        assert pair is not None
        assert pair.review_decision == "dismissed"
        assert SimilarityPair.count_where(
            question_id=world["questions"][1]) == 0
        row = AuditLog.list_recent(1)[0]
        assert row.action == "similarity_refresh"
        assert row.target_type == "exam"
        assert row.target_id == world["exam"]
        assert row.details == {"question_ids": [world["questions"][0]]}

        submission_id = world["submissions"][(0, 0)]
        Submission.find_by_id(submission_id).save(code=CODE_TWO)

    stale = client.get(pair_url(pair_id))
    assert stale.status_code == 302
    assert similarity_url(world["exam"]) in stale.headers["Location"]

    refreshed = client.post(refresh_url(world["exam"]), data={})
    assert refreshed.status_code == 302
    with app.app_context():
        assert SimilarityPair.find_by_id(pair_id) is None
        pairs = SimilarityPair.list_for_question(world["questions"][0])
        assert len(pairs) == 1
        assert pairs[0].flagged is True
        assert pairs[0].local_score == 1.0
        assert pairs[0].review_decision is None


def test_not_enough_submissions_status_is_shown_without_pairs(
        app, client, login, user_id, make_user):
    world = seed_world(app, user_id, make_user, opt_in=(True,), student_count=1)
    login(TEACHER)
    page = client.get(similarity_url(world["exam"])).get_data(as_text=True)
    assert "Not enough submissions" in page
    with app.app_context():
        assert SimilarityPair.count_where(
            question_id=world["questions"][0]) == 0


# ---------- pair detail and review ----------

def test_pair_detail_escapes_code_and_evidence_and_shows_advisory_disclaimer(
        app, client, login, user_id, make_user):
    world = seed_world(app, user_id, make_user, opt_in=(True,))
    with app.app_context():
        for index in (0, 1):
            Submission.find_by_id(
                world["submissions"][(index, 0)]).save(code=XSS_CODE)
    pair_id = first_pair(app, client, login, world)

    response = client.get(pair_url(pair_id))
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "Potential similarity only" in page
    assert "not proof of misconduct" in page.lower()
    assert "never changes grades" in page.lower()
    assert "1.0000" in page
    assert "&lt;script&gt;alert(" in page
    assert "<script>alert('xss')</script>" not in page
    assert 'name="csrf_token"' in page
    assert 'name="decision"' in page
    assert 'name="note"' in page


def test_review_records_decision_note_and_audit_without_grade_changes(
        app, client, login, user_id, make_user, audit_rows):
    world = seed_world(app, user_id, make_user, opt_in=(True,))
    pair_id = first_pair(app, client, login, world)
    submission_ids = [world["submissions"][(0, 0)], world["submissions"][(1, 0)]]
    with app.app_context():
        GradeOverride.save_for(
            submission_ids[0], world["teacher"], Decimal("6.00"),
            "Existing override", when=NOW)

    response = client.post(review_url(pair_id), data={
        "decision": "follow_up",
        "note": "  Compare the approach with both students.  ",
    })
    assert response.status_code == 302
    assert response.headers["Location"].endswith(pair_url(pair_id))
    with app.app_context():
        pair = SimilarityPair.find_by_id(pair_id)
        assert pair.review_decision == "follow_up"
        assert pair.reviewed_by == world["teacher"]
        assert pair.reviewed_at is not None
        assert pair.review_note == "Compare the approach with both students."
        row = AuditLog.list_recent(1)[0]
        assert row.action == "similarity_review"
        assert row.target_type == "similarity_pair"
        assert row.target_id == pair_id
        assert row.details == {
            "exam_id": world["exam"],
            "question_id": world["questions"][0],
            "decision": "follow_up",
            "note": "Compare the approach with both students.",
        }
        for submission_id in submission_ids:
            assert float(Submission.find_by_id(
                submission_id).auto_score) == 7.50
        override = GradeOverride.find_for_submission(submission_ids[0])
        assert float(override.manual_score) == 6.00
        assert override.comment == "Existing override"
        assert GradeOverride.count_where(submission_id=submission_ids[1]) == 0
        assert AuditLog.count_where(action="grade_override") == 0

    page = client.get(pair_url(pair_id)).get_data(as_text=True)
    assert "Follow up" in page
    assert "Compare the approach with both students." in page

    cleared = client.post(review_url(pair_id), data={
        "decision": "dismissed", "note": ""})
    assert cleared.status_code == 302
    with app.app_context():
        pair = SimilarityPair.find_by_id(pair_id)
        assert pair.review_decision == "dismissed"
        assert pair.review_note is None
        assert AuditLog.count_where(action="similarity_review") == 2

    notes = [row for row in audit_rows() if row["action"] == "similarity_review"]
    assert len(notes) == 2
    assert notes[1]["details"]["note"] is None


def test_review_escapes_note_and_validates_decision_and_note_length(
        app, client, login, user_id, make_user):
    world = seed_world(app, user_id, make_user, opt_in=(True,))
    pair_id = first_pair(app, client, login, world)
    assert client.get(pair_url(pair_id)).status_code == 200

    bad_decision = client.post(review_url(pair_id),
                               data={"decision": "accused", "note": "x"})
    assert bad_decision.status_code == 400
    assert "Choose dismiss or follow up." in bad_decision.get_data(as_text=True)

    long_note = client.post(review_url(pair_id),
                            data={"decision": "dismissed", "note": "x" * 2001})
    assert long_note.status_code == 400
    assert "2000 characters or fewer" in long_note.get_data(as_text=True)

    with app.app_context():
        pair = SimilarityPair.find_by_id(pair_id)
        assert pair.review_decision is None
        assert AuditLog.count_where(action="similarity_review") == 0

    escaped = client.post(review_url(pair_id), data={
        "decision": "follow_up", "note": "<b>review note</b>"})
    assert escaped.status_code == 302
    page = client.get(pair_url(pair_id)).get_data(as_text=True)
    assert "&lt;b&gt;review note&lt;/b&gt;" in page
    assert "<b>review note</b>" not in page


def test_review_and_detail_refuse_when_exam_off_question_opted_out_or_stale(
        app, client, login, user_id, make_user):
    world = seed_world(app, user_id, make_user, opt_in=(True,))
    pair_id = first_pair(app, client, login, world)

    with app.app_context():
        Question.find_by_id(
            world["questions"][0]).set_similarity_enabled(False)
    response = client.get(pair_url(pair_id))
    assert response.status_code == 302
    assert similarity_url(world["exam"]) in response.headers["Location"]
    assert client.post(review_url(pair_id),
                       data={"decision": "dismissed"}).status_code == 403

    with app.app_context():
        Question.find_by_id(
            world["questions"][0]).set_similarity_enabled(True)
        Submission.find_by_id(
            world["submissions"][(0, 0)]).save(code=CODE_THREE)
    response = client.get(pair_url(pair_id))
    assert response.status_code == 302
    assert similarity_url(world["exam"]) in response.headers["Location"]
    assert client.post(review_url(pair_id),
                       data={"decision": "dismissed"}).status_code == 403

    with app.app_context():
        Exam.find_by_id(world["exam"]).set_similarity_enabled(False)
        assert SimilarityPair.find_by_id(pair_id).review_decision is None


# ---------- results link and scope ----------

def test_results_page_links_to_similarity_with_state_badge(
        app, client, login, user_id, make_user):
    world = seed_world(app, user_id, make_user, exam_on=False, opt_in=(True,))
    login(TEACHER)
    page = client.get(
        f"/teacher/exams/{world['exam']}/results").get_data(as_text=True)
    assert 'id="similarityLink"' in page
    assert similarity_url(world["exam"]) in page
    assert "Token similarity detection" in page
    assert "Off" in page

    with app.app_context():
        Exam.find_by_id(world["exam"]).set_similarity_enabled(True)
    page = client.get(
        f"/teacher/exams/{world['exam']}/results").get_data(as_text=True)
    assert 'id="similarityLink"' in page
    assert "On" in page


def test_similarity_screen_contains_no_ai_or_external_provider_references(
        app, client, login, user_id, make_user):
    world = seed_world(app, user_id, make_user, exam_on=True, opt_in=(True,))
    pair_id = first_pair(app, client, login, world)
    pages = [
        client.get(similarity_url(world["exam"])).get_data(as_text=True),
        client.get(pair_url(pair_id)).get_data(as_text=True),
    ]
    for page in pages:
        lowered = page.lower()
        for forbidden in ("openrouter", "openai", "api key", "llm"):
            assert forbidden not in lowered

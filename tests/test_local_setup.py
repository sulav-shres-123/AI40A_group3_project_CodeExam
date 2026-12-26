"""Local development bootstrap tests: repair older schemas and seed demo data (opt-in only)."""
from app.database import get_db
from database.local_setup import ensure_local_schema
from app.models.exam import Exam
from app.models.question import Question
from app.models.test_case import TestCase as CaseRow
from database.seed_demo import seed_demo_if_needed


def test_local_schema_sync_is_a_noop_on_the_current_schema(app):
    with app.app_context():
        assert ensure_local_schema() == []


def test_local_schema_sync_repairs_an_older_database(app):
    with app.app_context():
        db = get_db()
        db.execute("DROP TABLE practice_attempts")
        db.execute("DROP TABLE grade_overrides")
        db.execute("DROP TABLE similarity_pairs")
        db.execute("ALTER TABLE questions DROP CHECK ck_questions_difficulty")
        db.execute("ALTER TABLE questions DROP COLUMN topic, DROP COLUMN difficulty, "
                   "DROP COLUMN similarity_enabled")
        db.execute("ALTER TABLE exams DROP COLUMN similarity_enabled")
        db.execute("ALTER TABLE users DROP COLUMN profile_photo")
        db.execute("ALTER TABLE submissions DROP CHECK ck_submissions_status")
        db.execute("ALTER TABLE submissions ADD CONSTRAINT ck_submissions_status "
                   "CHECK (status IN ('queued', 'running', 'graded'))")
        db.execute("ALTER TABLE submissions DROP INDEX idx_submissions_queue")

        changes = ensure_local_schema()

        assert "table practice_attempts" in changes
        assert "table grade_overrides" in changes
        assert "table similarity_pairs" in changes
        assert "users.profile_photo" in changes
        assert "exams.similarity_enabled" in changes
        assert "questions.topic" in changes
        assert "questions.difficulty" in changes
        assert "questions.similarity_enabled" in changes
        assert "submissions.ck_submissions_status" in changes
        assert "index idx_submissions_queue" in changes
        assert ensure_local_schema() == []


def test_demo_seed_fills_missing_rows_once(app):
    assert seed_demo_if_needed(app, verbose=False) is True
    assert seed_demo_if_needed(app, verbose=False) is False

    with app.app_context():
        db = get_db()
        assert db.fetch_one("SELECT COUNT(*) AS n FROM classes")["n"] == 8
        assert db.fetch_one("SELECT COUNT(*) AS n FROM exams")["n"] == 8
        assert db.fetch_one("SELECT COUNT(*) AS n FROM questions")["n"] == 15
        assert db.fetch_one("SELECT COUNT(*) AS n FROM test_cases")["n"] == 34
        assert db.fetch_one(
            "SELECT COUNT(*) AS n FROM users WHERE email = 'admin@codeexam.local'"
        )["n"] == 1
        assert db.fetch_one(
            "SELECT COUNT(*) AS n FROM users WHERE email = 'teacher@codeexam.local'"
        )["n"] == 1
        # 215 demo accounts plus the three accounts created by the test fixture.
        assert db.fetch_one("SELECT COUNT(*) AS n FROM users")["n"] == 218


def test_every_published_demo_question_can_be_submitted_and_has_a_hidden_test(app):
    seed_demo_if_needed(app, verbose=False)
    with app.app_context():
        for exam in Exam.find_all_where(status="published"):
            for question in Question.list_for_exam(exam.id):
                assert CaseRow.hidden_count(question.id) > 0, f"{exam.title}: {question.title}"


def test_demo_seed_repairs_questions_an_older_seed_left_without_tests(app):
    seed_demo_if_needed(app, verbose=False)
    with app.app_context():
        exam = Exam.find_one_where(title="Demo Midterm (workspace test)")
        with get_db().transaction() as db:
            for question in Question.list_for_exam(exam.id):
                db.execute("DELETE FROM test_cases WHERE question_id = %s", (question.id,))

    assert seed_demo_if_needed(app, verbose=False) is True
    assert seed_demo_if_needed(app, verbose=False) is False
    with app.app_context():
        questions = Question.list_for_exam(exam.id)
        assert len(questions) == 2
        assert all(CaseRow.hidden_count(question.id) > 0 for question in questions)

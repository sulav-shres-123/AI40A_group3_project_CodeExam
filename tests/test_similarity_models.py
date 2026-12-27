"""Models and schema for local token similarity toggles and pair rows."""
from datetime import datetime, timedelta

import pytest

from app.database import get_db
from app.models.exam import Exam
from app.models.question import Question
from app.models.similarity_pair import SimilarityPair
from app.models.submission import Submission
from tests.conftest import STUDENT, TEACHER

STARTED = datetime(2026, 12, 20, 9, 0)
CREATED_AT = datetime(2026, 12, 20, 10, 30)
REVIEWED_AT = datetime(2026, 12, 20, 11, 0)


def _run_sql(app, sql, params=()):
    with app.app_context():
        db = get_db()
        with db.transaction():
            return db.execute(sql, params)


@pytest.fixture
def world(app, user_id):
    teacher, student = user_id(TEACHER), user_id(STUDENT)
    with app.app_context():
        exam = Exam.create(teacher, "Midterm", 60, status="published")
        question = Question.create(exam.id, teacher, "Reverse", "Return reversed.")
        exam_id, question_id = exam.id, question.id
    session_id = _run_sql(
        app,
        "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at) "
        "VALUES (%s, %s, %s, %s)",
        (exam_id, student, STARTED, STARTED + timedelta(minutes=60)))
    with app.app_context():
        first = Submission.create_queued(session_id, question_id, "print(1)")
        second = Submission.create_queued(session_id, question_id, "print(2)")
    return {
        "teacher": teacher,
        "student": student,
        "exam": exam_id,
        "question": question_id,
        "session": session_id,
        "submission_a": first.id,
        "submission_b": second.id,
    }


def test_exam_and_question_similarity_default_off_and_can_toggle(app, world):
    with app.app_context():
        exam = Exam.find_by_id(world["exam"])
        question = Question.find_by_id(world["question"])
        assert exam.similarity_enabled is False
        assert question.similarity_enabled is False
        assert exam.to_dict()["similarity_enabled"] is False
        assert question.to_dict()["similarity_enabled"] is False

        exam = exam.set_similarity_enabled(True)
        question = question.set_similarity_enabled(True)
        assert exam.similarity_enabled is True
        assert question.similarity_enabled is True
        assert Exam.find_by_id(world["exam"]).to_dict()["similarity_enabled"] is True
        assert Question.find_by_id(world["question"]).to_dict()["similarity_enabled"] is True


def test_similarity_pair_round_trip_and_json_shared_features(app, world):
    with app.app_context():
        pair = SimilarityPair.create(
            exam_id=world["exam"], question_id=world["question"],
            submission_a_id=world["submission_a"], submission_b_id=world["submission_b"],
            local_score=0.8, shared_features=["same helper loop", "ID1 += NUM"],
            flagged=True, snapshot_hash="b" * 64, created_at=CREATED_AT)
        loaded = SimilarityPair.find_by_id(pair.id)
    assert loaded.flagged is True
    assert loaded.shared_features == ["same helper loop", "ID1 += NUM"]
    body = loaded.to_dict()
    assert body["local_score"] == 0.8
    assert body["review_decision"] is None
    assert body["created_at"] == CREATED_AT.isoformat()


def test_similarity_pair_requires_canonical_order_and_valid_scores(app, world):
    with app.app_context():
        with pytest.raises(ValueError):
            SimilarityPair.create(
                exam_id=world["exam"], question_id=world["question"],
                submission_a_id=world["submission_b"],
                submission_b_id=world["submission_a"],
                local_score=0.5, shared_features=[], flagged=False,
                snapshot_hash="c" * 64, created_at=CREATED_AT)
        with pytest.raises(ValueError):
            SimilarityPair.create(
                exam_id=world["exam"], question_id=world["question"],
                submission_a_id=world["submission_a"],
                submission_b_id=world["submission_b"],
                local_score=1.5, shared_features=[], flagged=False,
                snapshot_hash="c" * 64, created_at=CREATED_AT)
        with pytest.raises(ValueError):
            SimilarityPair.create(
                exam_id=world["exam"], question_id=world["question"],
                submission_a_id=world["submission_a"],
                submission_b_id=world["submission_b"],
                local_score=-0.1, shared_features=[], flagged=False,
                snapshot_hash="c" * 64, created_at=CREATED_AT)


def test_similarity_pair_record_review_stores_decision_and_note(app, world):
    with app.app_context():
        pair = SimilarityPair.create(
            exam_id=world["exam"], question_id=world["question"],
            submission_a_id=world["submission_a"], submission_b_id=world["submission_b"],
            local_score=0.9, shared_features=[], flagged=True,
            snapshot_hash="d" * 64, created_at=CREATED_AT)
        updated = pair.record_review("follow_up", world["teacher"],
                                     "  Check the helper together  ", when=REVIEWED_AT)
        assert updated.review_decision == "follow_up"
        assert updated.reviewed_by == world["teacher"]
        assert updated.reviewed_at == REVIEWED_AT
        assert updated.review_note == "Check the helper together"
        assert SimilarityPair.find_by_id(pair.id).to_dict()["review_decision"] == "follow_up"


def test_similarity_pair_record_review_validates_decision_and_note(app, world):
    with app.app_context():
        pair = SimilarityPair.create(
            exam_id=world["exam"], question_id=world["question"],
            submission_a_id=world["submission_a"], submission_b_id=world["submission_b"],
            local_score=0.9, shared_features=[], flagged=True,
            snapshot_hash="e" * 64, created_at=CREATED_AT)
        with pytest.raises(ValueError):
            pair.record_review("penalise", world["teacher"])
        with pytest.raises(ValueError):
            pair.record_review("dismissed", world["teacher"], "x" * 2001)
        with pytest.raises(ValueError):
            pair.record_review("dismissed", world["teacher"], 42)
        blank = pair.record_review("dismissed", world["teacher"], "   ", when=REVIEWED_AT)
        assert blank.review_note is None

"""Database-backed comparison tests for local token similarity."""
from datetime import datetime, timedelta

import pytest

from app.database import get_db
from app.models.exam import Exam
from app.models.grade_override import GradeOverride
from app.models.question import Question
from app.models.similarity_pair import SimilarityPair
from app.models.submission import Submission
from app.services.similarity import analyse_question, list_eligible_submissions
from tests.conftest import STUDENT, TEACHER

STARTED = datetime(2026, 12, 20, 9, 0)
NOW = datetime(2026, 12, 20, 10, 0)

BASE_CODE = (
    "def total(values):\n"
    "    result = 0\n"
    "    for value in values:\n"
    "        result += value\n"
    "    return result\n"
)
OTHER_CODE = (
    "def count_words(text):\n"
    "    words = text.split()\n"
    "    return len(words)\n"
)


def _run_sql(app, sql, params=()):
    with app.app_context():
        db = get_db()
        with db.transaction():
            return db.execute(sql, params)


def _add_session(app, exam_id, student_id, status="submitted"):
    return _run_sql(
        app,
        "INSERT INTO exam_sessions (exam_id, student_id, started_at, deadline_at, status) "
        "VALUES (%s, %s, %s, %s, %s)",
        (exam_id, student_id, STARTED, STARTED + timedelta(minutes=60), status))


def _submit(app, session_id, question_id, code):
    with app.app_context():
        return Submission.create_queued(session_id, question_id, code).id


def _enable(app, question_id):
    with app.app_context():
        Question.find_by_id(question_id).set_similarity_enabled(True)


@pytest.fixture
def classroom(app, user_id, make_user):
    teacher = user_id(TEACHER)
    with app.app_context():
        exam = Exam.create(teacher, "Final", 60, status="published")
        question = Question.create(
            exam.id, teacher, "Total", "Sum the values.",
            starter_code="def total(values):\n    pass\n")
        exam_id, question_id = exam.id, question.id
    students = [user_id(STUDENT), make_user("student"), make_user("student")]
    sessions = {student_id: _add_session(app, exam_id, student_id)
                for student_id in students}
    return {"teacher": teacher, "exam": exam_id, "question": question_id,
            "students": students, "sessions": sessions}


def _analyse(app, question_id, now=NOW):
    with app.app_context():
        question = Question.find_by_id(question_id)
        return analyse_question(question, now=now)


def _stored_pairs(app, question_id):
    with app.app_context():
        return SimilarityPair.list_for_question(question_id)


def test_eligible_submissions_only_include_final_submitted_or_expired_answers(app, classroom):
    first, second, active = classroom["students"]
    _run_sql(app, "UPDATE exam_sessions SET status = 'active' WHERE id = %s",
             (classroom["sessions"][active],))
    old_id = _submit(app, classroom["sessions"][first], classroom["question"], OTHER_CODE)
    newest_id = _submit(app, classroom["sessions"][first], classroom["question"], BASE_CODE)
    second_id = _submit(app, classroom["sessions"][second], classroom["question"], BASE_CODE)
    _submit(app, classroom["sessions"][active], classroom["question"], BASE_CODE)

    with app.app_context():
        rows = list_eligible_submissions(classroom["question"])

    assert [(row.submission_id, row.student_id) for row in rows] == [
        (newest_id, first), (second_id, second)]
    assert [row.code for row in rows] == [BASE_CODE, BASE_CODE]
    assert old_id not in {row.submission_id for row in rows}


def test_expired_sessions_are_eligible(app, classroom):
    first, second, _ = classroom["students"]
    _run_sql(app, "UPDATE exam_sessions SET status = 'expired' WHERE id = %s",
             (classroom["sessions"][second],))
    _submit(app, classroom["sessions"][first], classroom["question"], BASE_CODE)
    _submit(app, classroom["sessions"][second], classroom["question"], BASE_CODE)

    with app.app_context():
        rows = list_eligible_submissions(classroom["question"])
    assert len(rows) == 2


def test_analyse_question_stores_ranked_pairs_and_flags_threshold(app, classroom):
    first, second, third = classroom["students"]
    _submit(app, classroom["sessions"][first], classroom["question"], BASE_CODE)
    _submit(app, classroom["sessions"][second], classroom["question"], BASE_CODE)
    _submit(app, classroom["sessions"][third], classroom["question"], OTHER_CODE)
    _enable(app, classroom["question"])
    app.config["SIMILARITY_FLAG_THRESHOLD"] = 0.99
    app.config["SIMILARITY_MIN_SCORE"] = 0.25

    result = _analyse(app, classroom["question"])

    assert result.recomputed is True
    assert result.eligible_count == 3
    assert len(result.snapshot_hash) == 64
    assert result.pairs
    flagged = result.flagged_pairs
    assert len(flagged) == 1
    assert flagged[0].local_score == 1.0
    assert flagged[0].flagged is True
    assert flagged[0].exam_id == classroom["exam"]
    assert flagged[0].question_id == classroom["question"]
    assert flagged[0].submission_a_id < flagged[0].submission_b_id
    assert flagged[0].shared_features
    assert flagged[0].created_at == NOW
    assert all(pair.flagged is False for pair in result.pairs if pair.local_score < 0.99)
    assert len(_stored_pairs(app, classroom["question"])) == len(result.pairs)


def test_analyse_question_uses_configured_candidate_cap(app, classroom):
    for student_id in classroom["students"]:
        _submit(app, classroom["sessions"][student_id], classroom["question"], BASE_CODE)
    _enable(app, classroom["question"])
    app.config["SIMILARITY_MAX_CANDIDATES"] = 1

    result = _analyse(app, classroom["question"])

    assert result.recomputed is True
    assert len(result.pairs) == 1
    assert result.pairs[0].local_score == 1.0


def test_same_snapshot_reuses_rows_and_preserves_review(app, classroom):
    first, second, _ = classroom["students"]
    _submit(app, classroom["sessions"][first], classroom["question"], BASE_CODE)
    _submit(app, classroom["sessions"][second], classroom["question"], BASE_CODE)
    _enable(app, classroom["question"])
    app.config["SIMILARITY_FLAG_THRESHOLD"] = 0.5

    first_result = _analyse(app, classroom["question"])
    pair = first_result.flagged_pairs[0]
    with app.app_context():
        SimilarityPair.find_by_id(pair.id).record_review(
            "dismissed", classroom["teacher"], "Common solution", when=NOW)

    later = NOW + timedelta(minutes=5)
    second_result = _analyse(app, classroom["question"], now=later)

    assert second_result.recomputed is False
    assert [row.id for row in second_result.pairs] == [pair.id]
    assert second_result.flagged_pairs[0].review_decision == "dismissed"
    assert second_result.flagged_pairs[0].review_note == "Common solution"
    assert len(_stored_pairs(app, classroom["question"])) == 1


def test_changed_snapshot_replaces_old_pair_rows(app, classroom):
    first, second, third = classroom["students"]
    _submit(app, classroom["sessions"][first], classroom["question"], BASE_CODE)
    _submit(app, classroom["sessions"][second], classroom["question"], BASE_CODE)
    third_sub = _submit(app, classroom["sessions"][third], classroom["question"], OTHER_CODE)
    _enable(app, classroom["question"])
    app.config["SIMILARITY_FLAG_THRESHOLD"] = 0.5
    app.config["SIMILARITY_MIN_SCORE"] = 0.25

    first_result = _analyse(app, classroom["question"])
    old_pair_ids = {pair.id for pair in first_result.pairs}
    assert old_pair_ids

    # Student one resubmits a copy of student three's code, so the flagged pair changes.
    new_id = _submit(app, classroom["sessions"][first], classroom["question"], OTHER_CODE)
    second_result = _analyse(app, classroom["question"], now=NOW + timedelta(minutes=1))

    assert second_result.recomputed is True
    assert second_result.snapshot_hash != first_result.snapshot_hash
    current = _stored_pairs(app, classroom["question"])
    assert all(pair.id not in old_pair_ids for pair in current)
    flagged = second_result.flagged_pairs
    assert len(flagged) == 1
    assert {flagged[0].submission_a_id, flagged[0].submission_b_id} == {third_sub, new_id}
    assert flagged[0].local_score == 1.0


def test_fewer_than_two_eligible_clears_stale_rows(app, classroom):
    first, second, _ = classroom["students"]
    _submit(app, classroom["sessions"][first], classroom["question"], BASE_CODE)
    _submit(app, classroom["sessions"][second], classroom["question"], BASE_CODE)
    _enable(app, classroom["question"])
    app.config["SIMILARITY_FLAG_THRESHOLD"] = 0.5
    assert _analyse(app, classroom["question"]).pairs

    _run_sql(app, "UPDATE exam_sessions SET status = 'active' WHERE id = %s",
             (classroom["sessions"][second],))
    result = _analyse(app, classroom["question"], now=NOW + timedelta(minutes=1))

    assert result.recomputed is False
    assert result.eligible_count == 1
    assert result.pairs == ()
    assert _stored_pairs(app, classroom["question"]) == []


def test_disabled_question_refuses_analysis_and_keeps_stored_rows(app, classroom):
    first, second, _ = classroom["students"]
    _submit(app, classroom["sessions"][first], classroom["question"], BASE_CODE)
    _submit(app, classroom["sessions"][second], classroom["question"], BASE_CODE)
    _enable(app, classroom["question"])
    app.config["SIMILARITY_FLAG_THRESHOLD"] = 0.5
    stored = _analyse(app, classroom["question"]).pairs
    assert stored

    with app.app_context():
        question = Question.find_by_id(classroom["question"])
        question.set_similarity_enabled(False)
        with pytest.raises(ValueError):
            analyse_question(question)
        assert len(SimilarityPair.list_for_question(classroom["question"])) == len(stored)


def test_analysis_never_changes_scores_or_creates_grade_overrides(app, classroom):
    first, second, _ = classroom["students"]
    first_sub = _submit(app, classroom["sessions"][first], classroom["question"], BASE_CODE)
    _submit(app, classroom["sessions"][second], classroom["question"], BASE_CODE)
    _run_sql(app, "UPDATE submissions SET auto_score = 7.5 WHERE id = %s", (first_sub,))
    _enable(app, classroom["question"])
    app.config["SIMILARITY_FLAG_THRESHOLD"] = 0.5

    _analyse(app, classroom["question"])

    with app.app_context():
        row = get_db().fetch_one("SELECT auto_score FROM submissions WHERE id = %s",
                                 (first_sub,))
        assert float(row["auto_score"]) == 7.5
        assert GradeOverride.find_for_submission(first_sub) is None

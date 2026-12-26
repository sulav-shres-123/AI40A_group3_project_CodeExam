"""Pure unit tests for local token similarity helpers (no Flask or database)."""
import pytest

from app.services.similarity import (
    CodeSubmission,
    canonical_pair,
    is_flagged,
    local_similarity,
    normalise_code,
    prepare_submission,
    select_candidate_pairs,
    shingles,
    snapshot_hash,
)

BASE_CODE = (
    "def total(values):\n"
    "    result = 0\n"
    "    for value in values:\n"
    "        result += value\n"
    "    return result\n"
)

LONG_COMMENT = "students often forget to reset the accumulator here"


def _submission(submission_id, student_id, code):
    return CodeSubmission(submission_id, student_id, code)


def _pad_tokens(count):
    return "\n".join(f"x{index} = {index}" for index in range(count))


def test_normalise_code_renames_identifiers_and_drops_comments_and_layout():
    alpha = "def add(first, second):\n    # note\n    return first + second\n"
    beta = "def sum_values(a, b):\n    return a + b\n"
    assert normalise_code(alpha) == normalise_code(beta)
    tokens = normalise_code(alpha)
    assert "ID1" in tokens
    assert "first" not in tokens
    assert "#" not in tokens


def test_normalise_code_collapses_literal_values_by_type():
    assert normalise_code("x = 1\ny = 2.5\nz = 'hi'") == normalise_code(
        "a = 99\nb = 0.25\nc = \"bye\"")


def test_normalise_code_removes_starter_code_tokens():
    starter = "def solve(items):\n    pass\n"
    full = starter + "    return len(items)\n"
    tokens = normalise_code(full, starter_code=starter)
    assert tokens == ["return", "ID1", "(", "ID2", ")"]
    assert "def" not in tokens
    assert "pass" not in tokens

    skeleton = (
        "def solve(nums):\n"
        "    result = 0\n"
        "    for num in nums:\n"
        "        pass\n"
        "    return result\n"
    )
    filled = skeleton.replace("pass", "result += num")
    assert normalise_code(filled, starter_code=skeleton) == ["ID1", "+=", "ID2"]


def test_normalise_code_falls_back_on_invalid_syntax():
    tokens = normalise_code("def broken(:\n  return ???\n")
    assert tokens
    assert "return" in tokens


def test_shingles_and_local_similarity():
    tokens = normalise_code(BASE_CODE)
    assert shingles(tokens[:2]) == frozenset()
    assert shingles(tokens)
    same = local_similarity(tokens, tokens)
    assert same.jaccard == 1.0
    assert same.containment == 1.0
    assert same.score == 1.0

    renamed = normalise_code(BASE_CODE.replace("values", "items").replace("value", "item"))
    assert renamed == tokens

    unrelated = normalise_code("print('hello')\nprint('world')\n")
    different = local_similarity(tokens, unrelated)
    assert different.score < 0.25


def test_shingle_size_is_configurable_and_validated():
    tokens = ["ID1", "=", "NUM", "+", "ID2", "+", "ID3"]
    assert len(shingles(tokens, 3)) == 5
    assert len(shingles(tokens, 5)) == 3
    with pytest.raises(ValueError):
        shingles(tokens, 0)


def test_local_similarity_returns_zero_for_too_short_tokens():
    assert local_similarity(["ID1"], ["ID1"]).score == 0.0


def test_prepare_submission_finds_rare_literals_and_comments_but_not_starter():
    starter = '# starter comment that must be ignored\n"""starter docstring text"""\n'
    code = (
        starter
        + "# " + LONG_COMMENT + "\n"
        + "answer = 'a distinctive literal value'\n"
    )
    prepared = prepare_submission(code, starter_code=starter)
    assert LONG_COMMENT in prepared.rare_features
    assert "a distinctive literal value" in prepared.rare_features
    assert "starter comment that must be ignored" not in prepared.rare_features
    assert "starter docstring text" not in prepared.rare_features


def test_prepare_submission_marks_short_programs_low_confidence():
    assert prepare_submission("x = 1\n").low_confidence is True
    assert prepare_submission(_pad_tokens(30)).low_confidence is False


def test_canonical_pair_orders_ids_and_rejects_self_comparison():
    assert canonical_pair(9, 3) == (3, 9)
    assert canonical_pair(3, 9) == (3, 9)
    with pytest.raises(ValueError):
        canonical_pair(4, 4)


def test_snapshot_hash_is_order_independent_and_changes_with_code():
    first = _submission(2, 20, "print(2)")
    second = _submission(1, 10, "print(1)")
    baseline = snapshot_hash([first, second])
    assert snapshot_hash([second, first]) == baseline
    changed = _submission(2, 20, "print(3)")
    assert snapshot_hash([changed, second]) != baseline


def test_is_flagged_uses_inclusive_threshold():
    assert is_flagged(0.70, 0.70) is True
    assert is_flagged(0.6999, 0.70) is False


def test_select_candidate_pairs_respects_floor_and_cap():
    identical = BASE_CODE
    slightly_different = BASE_CODE + "print(total([1, 2]))\n"
    other = "print('completely unrelated program')\n"

    pairs = select_candidate_pairs([
        _submission(1, 10, identical),
        _submission(2, 11, slightly_different),
        _submission(3, 12, other),
    ], min_local_score=0.25, max_candidates=1)

    assert len(pairs) == 1
    assert (pairs[0].submission_a_id, pairs[0].submission_b_id) == (1, 2)
    assert pairs[0].local_score >= 0.25
    assert pairs[0].jaccard >= 0
    assert pairs[0].shared_features
    assert select_candidate_pairs([
        _submission(1, 10, identical), _submission(2, 11, other)
    ], min_local_score=0.5, max_candidates=20) == []


def test_select_candidate_pairs_includes_shared_rare_feature():
    shared = "# " + LONG_COMMENT + "\n"
    pairs = select_candidate_pairs([
        _submission(1, 10, shared + "a = 1\n"),
        _submission(2, 11, shared + "print('unrelated')\n"),
        _submission(3, 12, "def z():\n    return 42\n"),
    ], min_local_score=0.9, max_candidates=10)
    assert len(pairs) == 1
    pair = pairs[0]
    assert (pair.submission_a_id, pair.submission_b_id) == (1, 2)
    assert LONG_COMMENT in pair.shared_features
    assert pair.low_confidence is True


def test_select_candidate_pairs_keeps_each_students_strongest_match():
    # Student 10 owns submissions 1 and 3 and matches submission 3 best.
    # Student 11 owns submission 2. Both should see their strongest pairing.
    pairs = select_candidate_pairs([
        _submission(1, 10, _pad_tokens(20) + "\nprint('one')\n"),
        _submission(2, 11, _pad_tokens(20) + "\nprint('two')\n"),
        _submission(3, 10, _pad_tokens(5) + "\nprint('three')\n"),
    ], min_local_score=0.01, max_candidates=2)
    keys = {(pair.submission_a_id, pair.submission_b_id) for pair in pairs}
    assert len(keys) == 2
    assert all(pair.local_score >= 0 for pair in pairs)


def test_select_candidate_pairs_rejects_duplicates_and_zero_cap():
    assert select_candidate_pairs([
        _submission(1, 10, BASE_CODE), _submission(2, 11, BASE_CODE)
    ], max_candidates=0) == []
    with pytest.raises(ValueError):
        select_candidate_pairs([
            _submission(1, 10, BASE_CODE), _submission(1, 11, BASE_CODE)
        ])

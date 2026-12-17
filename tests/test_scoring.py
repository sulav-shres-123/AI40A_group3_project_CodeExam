"""US-22 (1/8): the partial-credit formula, tested on its own."""
from decimal import Decimal

import pytest

from app.services.scoring import partial_score


def test_three_of_five_on_a_ten_point_question_is_six():
    assert partial_score(10, 3, 5) == 6.0


def test_two_of_three_rounds_to_two_decimals():
    assert partial_score(10, 2, 3) == 6.67


@pytest.mark.parametrize("points, passed, total, expected", [
    (10, 0, 5, 0.0),        # nothing passed is a real zero
    (10, 5, 5, 10.0),       # everything passed is full points
    (10, 1, 1, 10.0),
    (10, 4, 2, 10.0),       # more passes than tests can never go above full points
    (10, 3, 0, 0.0),        # no tests at all is 0.0, never a division error
    (10, 0, 0, 0.0),
    (15, 1, 4, 3.75),
    (7, 2, 4, 3.5),
])
def test_bounds(points, passed, total, expected):
    assert partial_score(points, passed, total) == expected


def test_decimal_and_integer_points_return_a_float():
    score = partial_score(Decimal("12.5"), 3, 5)
    assert score == 7.5
    assert isinstance(score, float)


def test_passed_is_capped_with_decimal_points():
    assert partial_score(Decimal("10.00"), 9, 5) == 10.0

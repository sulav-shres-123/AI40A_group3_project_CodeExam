"""Partial-credit scoring (US-22).

A submission earns the question's points in proportion to the tests it passes:
score = passed / total * points, rounded to 2 decimals.
"""


def partial_score(points, passed, total):
    """The score for `passed` of `total` tests on a question worth `points`.

    Example: 3 of 5 tests on a 10-point question -> 6.0.
    No tests or no passes is 0.0; passing every test (or more, which cannot happen) is
    capped at the full points.
    """
    if total <= 0 or passed <= 0:
        return 0.0
    passed = min(passed, total)
    return round(float(points) * passed / total, 2)

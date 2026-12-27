"""US-22 (2/8): acceptance tests for the "trailing spaces are not a Wrong Answer" rule.

Covers output comparison (trailing whitespace is ignored, everything else still counts) and
the 7 statuses a test result can end up with.
"""
import pytest

from app.services import sandbox
from app.services.sandbox import Limits

LIMITS = Limits()


def raw(status_id, stdout="", stderr="", memory=1000, time=0.01, token="t"):
    return {"token": token, "status_id": status_id, "stdout": stdout, "stderr": stderr,
            "compile_output": "", "message": "", "time": time, "memory": memory, "exit_code": 0}


# ---- trailing whitespace is ignored --------------------------------------------------------------
@pytest.mark.parametrize("actual, expected", [
    ("3  \n", "3"),
    ("3\t\n", "3\n"),
    ("a \nb \n", "a\nb"),
    ("a\t\nb\n\n\n", "a\nb"),
    ("a\r\nb\r\n", "a\nb"),              # Windows line endings from a student's output
    ("42   \n\n", "42"),
    ("3", "3   \n\n"),                    # trailing whitespace in the expected value too
])
def test_trailing_whitespace_is_not_a_wrong_answer(actual, expected):
    assert sandbox.outputs_match(actual, expected)


@pytest.mark.parametrize("actual, expected", [
    (" 5", "5"),                          # leading spaces are real output
    ("a  b", "a b"),                      # spaces inside a line are real output
    ("a\n\nb", "a\nb"),                   # blank lines in the middle are real output
    ("5", "6"),                           # a different value
    ("Yes", "yes"),                       # case still counts
    ("", "0"),
])
def test_real_output_differences_are_still_wrong(actual, expected):
    assert not sandbox.outputs_match(actual, expected)


def test_normalise_output_strips_only_trailing_whitespace():
    assert sandbox.normalise_output("5   \n\n\n") == "5"
    assert sandbox.normalise_output("a\t\nb  \n") == "a\nb"
    assert sandbox.normalise_output(None) == ""
    assert sandbox.normalise_output("  lead\n") == "  lead"   # leading space kept


# ---- exactly 7 statuses, one per test result -----------------------------------------------------
def test_there_are_exactly_seven_statuses():
    assert sandbox.STATUSES == (
        "Accepted", "Wrong Answer", "Time Limit", "Memory Limit",
        "Compile Error", "Runtime Error", "Internal Error",
    )


def test_accepted_ignores_trailing_spaces():
    result = sandbox.map_status(raw(3, stdout="42   \n\n"), "42", LIMITS.memory_kb)
    assert result == sandbox.ACCEPTED


def test_different_stdout_is_wrong_answer():
    assert sandbox.map_status(raw(3, stdout="43\n"), "42", LIMITS.memory_kb) == sandbox.WRONG_ANSWER


def test_time_limit():
    assert sandbox.map_status(raw(5), "42", LIMITS.memory_kb) == sandbox.TIME_LIMIT


def test_memory_limit():
    over = dict(raw(7, stderr="MemoryError\n"), memory=LIMITS.memory_kb)
    assert sandbox.map_status(over, "42", LIMITS.memory_kb) == sandbox.MEMORY_LIMIT


def test_compile_error():
    assert sandbox.map_status(raw(6), "42", LIMITS.memory_kb) == sandbox.COMPILE_ERROR


def test_runtime_error():
    crash = raw(7, stderr="Traceback (most recent call last):\nZeroDivisionError\n")
    assert sandbox.map_status(crash, "42", LIMITS.memory_kb) == sandbox.RUNTIME_ERROR


@pytest.mark.parametrize("status_id", [13, 14, None])
def test_judge0_fault_is_internal_error(status_id):
    assert sandbox.map_status(raw(status_id), "42", LIMITS.memory_kb) == sandbox.INTERNAL_ERROR


def test_every_status_is_one_of_the_seven():
    samples = [
        (raw(3, stdout="42"), "42"),
        (raw(3, stdout="0"), "42"),
        (raw(5), "42"),
        (dict(raw(7, stderr="MemoryError"), memory=LIMITS.memory_kb), "42"),
        (raw(6), "42"),
        (raw(7, stderr="Traceback (most recent call last):\nValueError\n"), "42"),
        (raw(13), "42"),
    ]
    seen = {sandbox.map_status(sample, expected, LIMITS.memory_kb)
            for sample, expected in samples}
    assert seen == set(sandbox.STATUSES)

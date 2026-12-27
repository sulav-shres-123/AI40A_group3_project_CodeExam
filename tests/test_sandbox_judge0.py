"""US-21 acceptance tests against the REAL Judge0 sandbox.

They are skipped automatically when Judge0 isn't running, so `pytest` still passes on laptops
without Docker. To run only these:  pytest -m judge0
"""
import pytest

from app.services import sandbox
from app.services.judge0_client import Judge0Client
from app.services.sandbox import Limits, TestCase, run_tests

pytestmark = pytest.mark.judge0

FORK_BOMB = """
import os
while True:
    try:
        os.fork()
    except OSError:
        pass
"""


@pytest.fixture(scope="module")
def judge0():
    from app import create_app
    cfg = create_app().config
    client = Judge0Client.from_config(cfg)
    if not client.is_alive():
        pytest.skip("Judge0 is not running (cd judge0 && docker compose up -d)")
    return {"client": client, "language_id": cfg["JUDGE0_PYTHON_LANGUAGE_ID"], "limits": Limits.from_config(cfg)}


def run_one(judge0, code, stdin="", expected=None):
    return run_tests(code, [TestCase(1, stdin, expected)], client=judge0["client"],
                     language_id=judge0["language_id"], limits=judge0["limits"], max_wait=60)[0]


def test_correct_program_is_accepted_with_time_and_memory(judge0):
    result = run_one(judge0, "a, b = map(int, input().split())\nprint(a + b)", "2 3\n", "5")
    assert result.status == sandbox.ACCEPTED, result.stderr
    assert result.stdout.strip() == "5"
    assert result.time_ms is not None and result.memory_kb is not None


def test_wrong_output_is_wrong_answer(judge0):
    assert run_one(judge0, "print(6)", "", "5").status == sandbox.WRONG_ANSWER


def test_one_result_per_test(judge0):
    tests = [TestCase(i, f"{i}\n", str(i * 2)) for i in range(1, 4)]
    results = run_tests("print(int(input()) * 2)", tests, client=judge0["client"],
                        language_id=judge0["language_id"], limits=judge0["limits"], max_wait=60)
    assert [r.test_case_id for r in results] == [1, 2, 3]
    assert all(r.status == sandbox.ACCEPTED for r in results)


def test_infinite_loop_is_killed_by_the_time_limit(judge0):
    assert run_one(judge0, "while True:\n    pass").status == sandbox.TIME_LIMIT


def test_sleeping_forever_is_killed_by_the_wall_time_limit(judge0):
    assert run_one(judge0, "import time\ntime.sleep(60)").status == sandbox.TIME_LIMIT


def test_fork_bomb_is_stopped_and_the_next_run_is_fine(judge0):
    bomb = run_one(judge0, FORK_BOMB)
    assert bomb.status != sandbox.ACCEPTED
    assert bomb.status != sandbox.INTERNAL_ERROR, bomb.stderr
    after = run_one(judge0, "print('still fine')", "", "still fine")
    assert after.status == sandbox.ACCEPTED


def test_network_access_is_blocked(judge0):
    code = 'import urllib.request\nurllib.request.urlopen("http://example.com", timeout=3)\nprint("connected")'
    result = run_one(judge0, code)
    assert result.status == sandbox.RUNTIME_ERROR
    assert "connected" not in result.stdout


def test_too_much_memory_is_memory_limit(judge0):
    assert run_one(judge0, "x = bytearray(512 * 1024 * 1024)").status == sandbox.MEMORY_LIMIT


def test_syntax_error_is_compile_error(judge0):
    assert run_one(judge0, "print(").status == sandbox.COMPILE_ERROR


def test_crash_is_runtime_error(judge0):
    assert run_one(judge0, "print(1 / 0)").status == sandbox.RUNTIME_ERROR

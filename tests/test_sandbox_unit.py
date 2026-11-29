"""US-21 unit tests: status mapping, output comparison and the Judge0 client, with Judge0 faked.

These run on every laptop (no Docker needed). The real sandbox tests are in test_sandbox_judge0.py.
"""
import base64

import pytest
import requests

from app.services import sandbox
from app.services.judge0_client import Judge0Client, Judge0Error, Judge0Unavailable
from app.services.sandbox import Limits, TestCase, map_status, outputs_match, run_tests

LIMITS = Limits()   # 2 s CPU, 5 s wall, 128000 KB, 30 processes


def raw(status_id, stdout="", stderr="", memory=1000, time=0.01, token="t"):
    return {"token": token, "status_id": status_id, "stdout": stdout, "stderr": stderr,
            "compile_output": "", "message": "", "time": time, "memory": memory, "exit_code": 0}


# ---- output comparison ---------------------------------------------------------------------------
@pytest.mark.parametrize("actual, expected", [
    ("5\n", "5"),
    ("5   \n\n\n", "5\n"),
    ("a \nb\t\n", "a\nb"),
])
def test_trailing_whitespace_is_ignored(actual, expected):
    assert outputs_match(actual, expected)


def test_different_output_does_not_match():
    assert not outputs_match("5\n", "6\n")
    assert not outputs_match(" 5", "5")          # leading spaces still count


# ---- status mapping: every Judge0 status lands on exactly one of our 7 -------------------------
def test_finished_with_right_output_is_accepted():
    assert map_status(raw(3, stdout="5\n"), "5", LIMITS.memory_kb) == sandbox.ACCEPTED


def test_finished_with_wrong_output_is_wrong_answer():
    assert map_status(raw(3, stdout="6\n"), "5", LIMITS.memory_kb) == sandbox.WRONG_ANSWER


def test_no_expected_output_just_needs_to_finish():
    assert map_status(raw(3, stdout="anything"), None, LIMITS.memory_kb) == sandbox.ACCEPTED


def test_time_limit():
    assert map_status(raw(5), "5", LIMITS.memory_kb) == sandbox.TIME_LIMIT


def test_compile_error():
    assert map_status(raw(6), "5", LIMITS.memory_kb) == sandbox.COMPILE_ERROR


def test_python_syntax_error_is_a_compile_error():
    stderr = '  File "script.py", line 1\n    print(\n         ^\nSyntaxError: unexpected EOF while parsing\n'
    assert map_status(raw(11, stderr=stderr), "5", LIMITS.memory_kb) == sandbox.COMPILE_ERROR


def test_indentation_error_is_a_compile_error():
    stderr = '  File "script.py", line 2\n    x = 1\n    ^\nIndentationError: expected an indented block\n'
    assert map_status(raw(11, stderr=stderr), "5", LIMITS.memory_kb) == sandbox.COMPILE_ERROR


def test_syntax_error_raised_while_running_stays_a_runtime_error():
    stderr = ('Traceback (most recent call last):\n  File "script.py", line 1, in <module>\n'
              '    eval("1 +")\nSyntaxError: unexpected EOF while parsing\n')
    assert map_status(raw(11, stderr=stderr), "5", LIMITS.memory_kb) == sandbox.RUNTIME_ERROR


def test_memory_error_is_memory_limit():
    stderr = 'Traceback (most recent call last):\n  File "script.py", line 1\nMemoryError\n'
    assert map_status(raw(11, stderr=stderr), "5", LIMITS.memory_kb) == sandbox.MEMORY_LIMIT


def test_memory_at_the_limit_is_memory_limit():
    assert map_status(raw(7, memory=LIMITS.memory_kb), "5", LIMITS.memory_kb) == sandbox.MEMORY_LIMIT


@pytest.mark.parametrize("status_id", [7, 8, 9, 10, 11, 12])
def test_other_crashes_are_runtime_errors(status_id):
    stderr = "Traceback (most recent call last):\nZeroDivisionError: division by zero\n"
    assert map_status(raw(status_id, stderr=stderr), "5", LIMITS.memory_kb) == sandbox.RUNTIME_ERROR


@pytest.mark.parametrize("status_id", [13, 14, 99, None])
def test_judge0_faults_are_internal_errors_never_wrong_answer(status_id):
    assert map_status(raw(status_id), "5", LIMITS.memory_kb) == sandbox.INTERNAL_ERROR


def test_there_are_exactly_seven_statuses():
    assert len(set(sandbox.STATUSES)) == 7


# ---- run_tests with a fake Judge0 ------------------------------------------------------------------
class FakeJudge0:
    """Stands in for Judge0Client. `answers` maps stdin → list of raw results returned on each poll."""

    def __init__(self, answers):
        self.answers = answers
        self.submitted = []
        self.polls = 0
        self._by_token = {}

    def submit_batch(self, code, stdins, language_id, limits):
        self.submitted.append({"code": code, "stdins": list(stdins), "language_id": language_id,
                               "limits": limits})
        tokens = []
        for stdin in stdins:
            token = f"tok-{len(self._by_token)}"
            self._by_token[token] = list(self.answers[stdin])
            tokens.append(token)
        return tokens

    def get_batch(self, tokens):
        self.polls += 1
        out = []
        for token in tokens:
            queue = self._by_token[token]
            answer = queue.pop(0) if len(queue) > 1 else queue[0]
            out.append({**answer, "token": token})
        return out


def run(fake, tests, max_wait=5):
    return run_tests("print(input())", tests, client=fake, language_id=71, limits=LIMITS,
                     max_wait=max_wait, poll_interval=0, sleep=lambda s: None)


def test_one_result_per_test_in_order_with_all_fields():
    fake = FakeJudge0({"1\n": [raw(3, stdout="1\n", time=0.012, memory=9000)],
                       "2\n": [raw(3, stdout="oops\n")]})
    results = run(fake, [TestCase("a", "1\n", "1"), TestCase("b", "2\n", "2")])
    assert [r.test_case_id for r in results] == ["a", "b"]
    assert [r.status for r in results] == [sandbox.ACCEPTED, sandbox.WRONG_ANSWER]
    first = results[0]
    assert (first.stdout, first.time_ms, first.memory_kb) == ("1\n", 12, 9000)
    assert first.judge0_token == "tok-0"


def test_limits_and_language_are_sent_and_network_is_never_requested():
    fake = FakeJudge0({"": [raw(3)]})
    run(fake, [TestCase(1, "")])
    sent = fake.submitted[0]
    assert sent["language_id"] == 71
    assert sent["limits"] == {"cpu_time_limit": 2.0, "wall_time_limit": 5.0, "memory_limit": 128000,
                              "max_processes_and_or_threads": 30, "max_file_size": 1024}
    assert "enable_network" not in sent["limits"]


def test_waits_while_judge0_is_still_working():
    fake = FakeJudge0({"x": [raw(1), raw(2), raw(3, stdout="x")]})
    results = run(fake, [TestCase(1, "x", "x")])
    assert results[0].status == sandbox.ACCEPTED
    assert fake.polls == 3


def test_gives_up_after_max_wait_with_internal_error_not_zero():
    fake = FakeJudge0({"x": [raw(2)]})            # stays "Processing" forever
    ticks = iter(range(100))
    results = run_tests("code", [TestCase(1, "x", "x")], client=fake, language_id=71, limits=LIMITS,
                        max_wait=3, poll_interval=0, sleep=lambda s: None, clock=lambda: next(ticks))
    assert results[0].status == sandbox.INTERNAL_ERROR
    assert results[0].judge0_token is None


def test_more_than_twenty_tests_are_sent_in_batches():
    answers = {str(i): [raw(3, stdout=str(i))] for i in range(45)}
    fake = FakeJudge0(answers)
    results = run(fake, [TestCase(i, str(i), str(i)) for i in range(45)])
    assert [len(s["stdins"]) for s in fake.submitted] == [20, 20, 5]
    assert all(r.status == sandbox.ACCEPTED for r in results)


def test_huge_output_is_truncated():
    fake = FakeJudge0({"": [raw(3, stdout="x" * 200_000)]})
    result = run(fake, [TestCase(1, "", None)])[0]
    assert len(result.stdout) < 70_000
    assert result.stdout.endswith("(output truncated)")


def test_no_tests_means_no_calls():
    fake = FakeJudge0({})
    assert run(fake, []) == []
    assert fake.submitted == []


def test_run_tests_reads_settings_from_flask_config(app, monkeypatch):
    fake = FakeJudge0({"": [raw(3)]})
    monkeypatch.setattr(sandbox.Judge0Client, "from_config", classmethod(lambda cls, cfg: fake))
    with app.app_context():
        result = run_tests("print(1)", [TestCase(1, "")], poll_interval=0, sleep=lambda s: None)[0]
    assert result.status == sandbox.ACCEPTED
    assert fake.submitted[0]["language_id"] == app.config["JUDGE0_PYTHON_LANGUAGE_ID"]
    assert fake.submitted[0]["limits"]["memory_limit"] == app.config["JUDGE0_MEMORY_LIMIT_KB"]


# ---- Judge0Client over a fake HTTP session ---------------------------------------------------------
class FakeResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload
        self.text = str(payload)

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        if self.error:
            raise self.error
        return self.response


def b64(text):
    return base64.b64encode(text.encode()).decode()


def test_client_sends_token_and_base64_and_returns_tokens():
    session = FakeSession(FakeResponse(201, [{"token": "abc"}, {"token": "def"}]))
    client = Judge0Client("http://judge0:2358/", "secret", session=session)
    tokens = client.submit_batch("print(1)", ["a", "b"], 71, {"cpu_time_limit": 2})
    assert tokens == ["abc", "def"]
    method, url, kwargs = session.calls[0]
    assert (method, url) == ("POST", "http://judge0:2358/submissions/batch")
    assert kwargs["headers"]["X-Auth-Token"] == "secret"
    first = kwargs["json"]["submissions"][0]
    assert base64.b64decode(first["source_code"]).decode() == "print(1)"
    assert first["cpu_time_limit"] == 2


def test_client_decodes_results():
    payload = {"submissions": [{"token": "abc", "status": {"id": 3, "description": "Accepted"},
                                "stdout": b64("hi\n"), "stderr": None, "compile_output": None,
                                "message": None, "time": "0.015", "memory": 3100, "exit_code": 0}]}
    client = Judge0Client("http://judge0:2358", session=FakeSession(FakeResponse(200, payload)))
    result = client.get_batch(["abc"])[0]
    assert (result["status_id"], result["stdout"], result["time"], result["memory"]) == (3, "hi\n", 0.015, 3100)
    assert result["stderr"] == ""


def test_judge0_down_raises_unavailable_so_the_submission_stays_queued():
    client = Judge0Client("http://judge0:2358",
                          session=FakeSession(error=requests.ConnectionError("refused")))
    with pytest.raises(Judge0Unavailable):
        client.submit_batch("x", ["a"], 71, {})
    assert client.is_alive() is False


def test_judge0_server_error_raises_unavailable():
    client = Judge0Client("http://judge0:2358", session=FakeSession(FakeResponse(503, {})))
    with pytest.raises(Judge0Unavailable):
        client.about()


def test_wrong_token_is_a_clear_config_error():
    client = Judge0Client("http://judge0:2358", "wrong", session=FakeSession(FakeResponse(401, {})))
    with pytest.raises(Judge0Error, match="JUDGE0_AUTH_TOKEN"):
        client.about()


def test_refused_run_is_reported():
    session = FakeSession(FakeResponse(201, [{"language_id": ["language with id 999 doesn't exist"]}]))
    with pytest.raises(Judge0Error, match="refused"):
        Judge0Client("http://judge0:2358", session=session).submit_batch("x", ["a"], 999, {})


def test_batch_size_is_limited():
    with pytest.raises(ValueError):
        Judge0Client("http://judge0:2358", session=FakeSession()).submit_batch("x", ["a"] * 21, 71, {})

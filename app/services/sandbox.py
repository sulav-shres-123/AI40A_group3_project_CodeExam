"""Run student code against test cases in the Judge0 sandbox and give each test one of our 7 statuses (US-21).

Exam submissions are queued and graded in the background: the worker (US-20) calls run_tests() for
them, because running every test can take several seconds. A web request calls it directly only when
someone is waiting for the result: Run sample tests, the server fallback for Run code, practice and
homework attempts, and a teacher's check of a student's question.

    results = run_tests(code, [TestCase(id=1, stdin="2 3\\n", expected_output="5\\n")])
    results[0].status  ->  "Accepted"

Nothing is stored here. The caller decides what to keep: the worker saves one submission_results row
per test.
"""
import re
import time
from dataclasses import dataclass

from app.services.judge0_client import MAX_BATCH_SIZE, Judge0Client

# ---- our 7 statuses (exactly one per test result) ---------------------------------------------
ACCEPTED = "Accepted"
WRONG_ANSWER = "Wrong Answer"
TIME_LIMIT = "Time Limit"
MEMORY_LIMIT = "Memory Limit"
COMPILE_ERROR = "Compile Error"
RUNTIME_ERROR = "Runtime Error"
INTERNAL_ERROR = "Internal Error"   # a system fault: retried and flagged in US-22, never scored as 0
STATUSES = (ACCEPTED, WRONG_ANSWER, TIME_LIMIT, MEMORY_LIMIT, COMPILE_ERROR, RUNTIME_ERROR, INTERNAL_ERROR)

# ---- Judge0's status ids -----------------------------------------------------------------------
J_IN_QUEUE, J_PROCESSING = 1, 2
J_ACCEPTED, J_WRONG_ANSWER, J_TIME_LIMIT, J_COMPILE_ERROR = 3, 4, 5, 6
J_RUNTIME_ERRORS = range(7, 13)     # SIGSEGV, SIGXFSZ, SIGFPE, SIGABRT, NZEC, Other
# 13 Internal Error and 14 Exec Format Error (and anything unknown) become INTERNAL_ERROR.

MAX_OUTPUT_CHARS = 64 * 1024        # one student can't fill the database with a print loop
TRUNCATED_NOTE = "\n… (output truncated)"

# Python reports a syntax error in the student's file without a traceback; a SyntaxError raised
# at run time (e.g. by eval) has one and stays a Runtime Error.
_SYNTAX_LINE = re.compile(r"^(SyntaxError|IndentationError|TabError)\b", re.MULTILINE)
_MEMORY_MARKERS = ("MemoryError", "Cannot allocate memory", "std::bad_alloc")


@dataclass(frozen=True)
class TestCase:
    __test__ = False                # tells pytest this is not a test class
    id: object                      # test_cases.id, or anything else that identifies the test
    stdin: str
    expected_output: object = None  # None = just run it (no comparison)


@dataclass(frozen=True)
class Limits:
    cpu_time_s: float = 2.0
    wall_time_s: float = 5.0
    memory_kb: int = 128000
    max_processes: int = 30
    max_file_size_kb: int = 1024

    @classmethod
    def from_config(cls, config):
        return cls(config["JUDGE0_CPU_TIME_LIMIT"], config["JUDGE0_WALL_TIME_LIMIT"],
                   config["JUDGE0_MEMORY_LIMIT_KB"], config["JUDGE0_MAX_PROCESSES"],
                   config["JUDGE0_MAX_FILE_SIZE_KB"])

    def to_judge0(self):
        return {
            "cpu_time_limit": self.cpu_time_s,
            "wall_time_limit": self.wall_time_s,
            "memory_limit": self.memory_kb,
            "max_processes_and_or_threads": self.max_processes,
            "max_file_size": self.max_file_size_kb,
        }


@dataclass(frozen=True)
class TestRunResult:
    """One future test_results row: exactly one status, plus stdout, stderr, time and memory."""
    __test__ = False
    test_case_id: object
    status: str
    stdout: str
    stderr: str
    time_ms: object                 # int, or None if Judge0 didn't report it
    memory_kb: object               # int, or None
    judge0_token: object            # str, or None if it never reached Judge0


# ---- output comparison -------------------------------------------------------------------------
def normalise_output(text):
    """Ignore trailing whitespace on every line and blank lines at the end."""
    return "\n".join(line.rstrip() for line in (text or "").rstrip().splitlines())


def outputs_match(actual, expected):
    return normalise_output(actual) == normalise_output(expected)


def truncate(text):
    if text and len(text) > MAX_OUTPUT_CHARS:
        return text[:MAX_OUTPUT_CHARS] + TRUNCATED_NOTE
    return text or ""


# ---- Judge0 status → our status ----------------------------------------------------------------
def map_status(raw, expected_output, memory_limit_kb):
    """Turn one raw Judge0 result into exactly one of our 7 statuses."""
    status_id = raw.get("status_id")
    stderr = raw.get("stderr") or ""
    memory = raw.get("memory")

    if status_id == J_ACCEPTED:                 # the program finished normally
        if expected_output is None or outputs_match(raw.get("stdout"), expected_output):
            return ACCEPTED
        return WRONG_ANSWER
    if status_id == J_WRONG_ANSWER:             # only if expected_output was ever sent to Judge0
        return WRONG_ANSWER
    if status_id == J_TIME_LIMIT:
        return TIME_LIMIT
    if status_id == J_COMPILE_ERROR:
        return COMPILE_ERROR
    if status_id in J_RUNTIME_ERRORS:
        if any(marker in stderr for marker in _MEMORY_MARKERS) or (memory and memory >= memory_limit_kb):
            return MEMORY_LIMIT                 # Judge0 has no separate memory status
        if _SYNTAX_LINE.search(stderr) and "Traceback (most recent call last)" not in stderr:
            return COMPILE_ERROR                # Python isn't compiled, so syntax errors arrive here
        return RUNTIME_ERROR
    return INTERNAL_ERROR


def _to_result(test, raw, memory_limit_kb):
    if raw is None:                             # we gave up waiting for Judge0
        return TestRunResult(test.id, INTERNAL_ERROR, "", "Judge0 did not finish in time.", None, None, None)
    stderr = raw.get("stderr") or raw.get("compile_output") or ""
    if not stderr and raw.get("status_id") not in (J_ACCEPTED, J_WRONG_ANSWER, J_TIME_LIMIT):
        stderr = raw.get("message") or ""       # e.g. "Exited with error status 1"
    time_s = raw.get("time")
    return TestRunResult(
        test_case_id=test.id,
        status=map_status(raw, test.expected_output, memory_limit_kb),
        stdout=truncate(raw.get("stdout")),
        stderr=truncate(stderr),
        time_ms=round(time_s * 1000) if time_s is not None else None,
        memory_kb=raw.get("memory"),
        judge0_token=raw.get("token"),
    )


# ---- running --------------------------------------------------------------------------------------
def _wait_for(client, tokens, poll_interval, deadline, sleep, clock):
    """Poll Judge0 until every run has finished or the deadline passes. Missing ones stay None."""
    finished = {}
    pending = list(tokens)
    while pending:
        for raw in client.get_batch(pending):
            if raw["status_id"] not in (J_IN_QUEUE, J_PROCESSING):
                finished[raw["token"]] = raw
        pending = [t for t in pending if t not in finished]
        if not pending or clock() >= deadline:
            break
        sleep(poll_interval)
    return [finished.get(t) for t in tokens]


def run_tests(code, tests, *, client=None, language_id=None, limits=None, max_wait=None,
              poll_interval=0.5, sleep=time.sleep, clock=time.monotonic):
    """Run `code` once per test in Judge0 and return one TestRunResult per test, in order.

    Anything not given comes from the Flask config (needs an app context, as the worker has).
    Raises Judge0Unavailable if Judge0 can't be reached, so the caller can keep the submission queued.
    """
    if not tests:
        return []
    if client is None or language_id is None or limits is None or max_wait is None:
        from flask import current_app
        cfg = current_app.config
        client = client or Judge0Client.from_config(cfg)
        language_id = language_id or cfg["JUDGE0_PYTHON_LANGUAGE_ID"]
        limits = limits or Limits.from_config(cfg)
        max_wait = max_wait or cfg["JUDGE0_MAX_WAIT_SECONDS"]

    results = []
    for start in range(0, len(tests), MAX_BATCH_SIZE):
        chunk = tests[start:start + MAX_BATCH_SIZE]
        tokens = client.submit_batch(code, [t.stdin for t in chunk], language_id, limits.to_judge0())
        raws = _wait_for(client, tokens, poll_interval, clock() + max_wait, sleep, clock)
        results.extend(_to_result(test, raw, limits.memory_kb) for test, raw in zip(chunk, raws))
    return results

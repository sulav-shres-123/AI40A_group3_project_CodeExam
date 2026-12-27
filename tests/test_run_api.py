"""US-21: students run Python in the browser and it executes in the Judge0 sandbox.

The Judge0 service is faked here, so these tests run on every laptop (no Docker).
"""
import pytest

from app.controllers.api import run_api
from app.services.judge0_client import Judge0Error, Judge0Unavailable
from app.services.sandbox import TestRunResult
from tests.conftest import STUDENT, TEACHER


def _fake_result(status="Accepted", stdout="5\n"):
    def fake_run(code, tests, **kwargs):
        return [TestRunResult(test.id, status, stdout, "", 12, 9000, "tok") for test in tests]
    return fake_run


# ---------- who may run code ----------

def test_visitors_must_log_in(client):
    response = client.post("/api/student/run", json={"code": "print(1)"})
    assert response.status_code == 401
    assert response.get_json()["error"] == "login_required"


def test_teachers_cannot_run_student_code(client, login):
    login(TEACHER)
    assert client.post("/api/student/run", json={"code": "print(1)"}).status_code == 403


# ---------- validation ----------

def test_empty_code_is_rejected_without_running(client, login, monkeypatch):
    login(STUDENT)
    called = {"n": 0}

    def fake_run(*args, **kwargs):
        called["n"] += 1
        return []

    monkeypatch.setattr(run_api, "run_tests", fake_run)
    response = client.post("/api/student/run", json={"code": "   "})
    assert response.status_code == 400
    assert response.get_json()["error"] == "validation"
    assert called["n"] == 0


def test_non_object_body_is_rejected(client, login):
    login(STUDENT)
    assert client.post("/api/student/run", json=["print(1)"]).status_code == 400


# ---------- happy path ----------

def test_student_code_runs_and_returns_the_result(client, login, monkeypatch):
    login(STUDENT)
    calls = {}

    def fake_run(code, tests, **kwargs):
        calls["code"] = code
        calls["tests"] = tests
        return [TestRunResult(test.id, "Accepted", "5\n", "", 12, 9000, "tok")
                for test in tests]

    monkeypatch.setattr(run_api, "run_tests", fake_run)
    response = client.post("/api/student/run", json={"code": "print(5)"})

    assert response.status_code == 200
    body = response.get_json()
    assert body["status"] == "Accepted"
    assert body["stdout"] == "5\n"
    assert body["stderr"] == ""
    assert body["time_ms"] == 12
    assert body["memory_kb"] == 9000
    assert calls["code"] == "print(5)"


def test_wrong_answer_status_is_passed_through(client, login, monkeypatch):
    login(STUDENT)
    monkeypatch.setattr(run_api, "run_tests", _fake_result("Wrong Answer", "6\n"))
    response = client.post("/api/student/run", json={"code": "print(6)"})
    assert response.status_code == 200
    assert response.get_json()["status"] == "Wrong Answer"


def test_stdin_is_forwarded_to_the_sandbox(client, login, monkeypatch):
    login(STUDENT)
    seen = {}

    def fake_run(code, tests, **kwargs):
        seen["stdin"] = tests[0].stdin
        return [TestRunResult(tests[0].id, "Accepted", "9\n", "", 12, 9000, "tok")]

    monkeypatch.setattr(run_api, "run_tests", fake_run)
    response = client.post("/api/student/run",
                           json={"code": "print(int(a) + int(b))", "stdin": "4 5\n"})

    assert response.status_code == 200
    assert seen["stdin"] == "4 5\n"


def test_oversized_stdin_is_rejected(client, login):
    login(STUDENT)
    response = client.post("/api/student/run",
                           json={"code": "print(1)", "stdin": "x" * 20001})
    assert response.status_code == 400
    assert response.get_json()["error"] == "validation"


# ---------- sandbox failures ----------

def test_sandbox_down_is_a_friendly_error(client, login, monkeypatch):
    login(STUDENT)

    def fake_run(*args, **kwargs):
        raise Judge0Unavailable("down")

    monkeypatch.setattr(run_api, "run_tests", fake_run)
    response = client.post("/api/student/run", json={"code": "print(5)"})
    assert response.status_code == 503
    assert "sandbox" in response.get_json()["message"].lower()


def test_judge0_config_error_is_reported(client, login, monkeypatch):
    login(STUDENT)

    def fake_run(*args, **kwargs):
        raise Judge0Error("Check JUDGE0_AUTH_TOKEN")

    monkeypatch.setattr(run_api, "run_tests", fake_run)
    response = client.post("/api/student/run", json={"code": "print(5)"})
    assert response.status_code == 502
    assert "JUDGE0_AUTH_TOKEN" in response.get_json()["message"]

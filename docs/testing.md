# Testing

```powershell
pytest                                                          # everything
pytest tests/test_auth.py                                       # one file
pytest tests/test_auth.py::test_logout_needs_post               # one test
pytest -m judge0                                                # only the real sandbox tests
pytest --cov=app --cov=worker                                   # with coverage
```

MySQL must be running. The tests use the `codeexam_test` database and rebuild it for every test, so they never
touch your development data. They refuse to run on a database whose name doesn't end in `_test`.

## The kinds of test

| Kind | What it checks | Examples |
|---|---|---|
| Unit | One calculation, with no website or database | `test_scoring.py`, `test_similarity_service.py`, `test_sandbox_unit.py` |
| API and page | A real request through routing, roles, rules and MySQL | `test_exams_api.py`, `test_pages.py` |
| Flow | A whole story from start to finish | `test_exam_journey.py`, `test_auto_submit_flow.py`, `test_partial_credit_flow.py` |
| Concurrency | Several real database connections at the same moment | `test_worker_claim.py`, `test_simultaneous_submit.py` |
| Sandbox | Harmful programs in the real Judge0 | `test_sandbox_judge0.py` |
| Measurement | Speed and load, run by hand | `scripts/load_test.py`, `page_test.py`, `index_test.py` |

**What is replaced by a fake.** Judge0, OpenRouter and email are replaced in ordinary tests, so these run without
the internet and give the same result every time. MySQL is always real, because our locking and constraints
depend on how it behaves. The sandbox tests use the real Judge0 and are skipped when it is off.

## Where each important rule is tested

| Rule | Test |
|---|---|
| Hidden tests never reach a student | `test_hidden_tests.py` |
| One attempt per student, and the server sets the deadline | `test_start_exam.py` |
| Nothing is accepted after the deadline | `test_session_questions.py`, `test_submit_exam.py` |
| An exam is submitted even if the browser is closed | `test_auto_submit_sweep.py`, `test_auto_submit_flow.py` |
| No answer is graded twice | `test_worker_claim.py` |
| A fault never loses an answer or scores it 0 | `test_worker_recovery.py` |
| A whole class can submit together | `test_simultaneous_submit.py` |
| Questions are locked once an exam starts | `test_lock_after_start.py` |
| Hints can't be used during an exam | `test_ai_hints.py`, `test_ai_hint_pages.py` |
| Similarity never changes a grade | `test_similarity_routes.py` |
| Only admins create accounts and change class lists | `test_accounts.py`, `test_classes_api.py` |
| Sign-in limits and security headers | `test_security.py` |
| Pooled connections don't leak data between requests | `test_connection_pool.py` |
| This documentation matches the application | `test_docs.py` |

## Writing a test

`tests/conftest.py` provides:

| Fixture | Gives you |
|---|---|
| `client` | A browser that sends requests to the app |
| `login(TEACHER)` | Signs that person in. Also `STUDENT` and `ADMIN` |
| `make_user("teacher")` | Creates another user and returns their id |
| `user_id(STUDENT)` | The id of a standard user |
| `app` | The application, for `with app.app_context():` |

```python
def test_students_cannot_create_exams(client, login):
    login(STUDENT)
    assert client.post("/api/exams", json={"title": "Mine"}).status_code == 403
```

To test a deadline, replace the clock instead of waiting:

```python
monkeypatch.setattr("app.services.clock.now", lambda: datetime(2026, 12, 10, 10, 0))
```

## What the tests don't cover

- JavaScript is checked only for the parts the server relies on. The editor and countdown are tested by hand.
- Screen readers and phones are tested by hand.
- There is no automatic run on GitHub yet, so whoever opens a pull request runs `pytest` first.

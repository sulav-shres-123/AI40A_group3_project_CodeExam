# US-21 · Isolated Execution – Detailed Plan

Sprint 1 · 12 h total (backend 8 h, frontend 1 h, testing 3 h) · 2 pts
Branches: `US-21` (from `dev`), `US-21-backend`, `US-21-frontend` (both from `US-21`)

> As the system, I want each submission run against all hidden tests in an isolated sandbox so that malicious code cannot harm the server or other students.

**Acceptance criteria**
1. Code runs in self-hosted Judge0 with network access disabled.
2. CPU time, wall time and memory limits are enforced per test.
3. A fork bomb or infinite loop is killed without affecting other submissions.
4. One result row is stored per test case with stdout, stderr, time and memory.

---

## Part 1 – The ideas behind this story

### What is a "sandbox" and why do we need one?
Students send us Python code and we have to run it. If we ran it directly on our server with `exec()` or `subprocess`, one student could:
- delete files (`os.remove`), read `.env` and steal the database password,
- run `while True: pass` and freeze the server,
- run a **fork bomb** (a program that keeps copying itself until the machine runs out of processes),
- use the internet to download answers or attack other machines.

A **sandbox** is a locked box where the code runs. It can't see our files, can't use the network, and gets only a small amount of CPU time, memory and processes. When it breaks a limit, the box kills it. Nothing outside the box is affected.

### What is Judge0?
Judge0 is a free, open-source program that is exactly this sandbox. Many coding-contest sites use it. You send it code plus input (stdin) over HTTP, it runs the code inside an isolated box (it uses a Linux tool called **isolate**), and it returns the output, errors, time used, memory used and a status (for example "Accepted" or "Time Limit Exceeded").

"**Self-hosted**" means we run Judge0 ourselves on our own machine, not through a paid online API. Nobody else sees students' code and there are no API costs.

### What is Docker and why is it here?
Judge0 is made of several programs: a web server, worker processes, a small database and Redis (a queue). Installing all of that by hand is painful. **Docker** packages each program into a "container", and **docker-compose** starts them all together with one command (`docker compose up -d`).

> **Don't mix up the databases.** Judge0 uses its *own* internal Postgres database for its queue. That's hidden inside Docker, and we never touch it. **Our app still uses MySQL 8** for everything. This doesn't break the module's MySQL requirement.

### How our app will talk to Judge0
```
Our Flask app / worker  ──HTTP──►  Judge0 server (localhost:2358)  ──►  Judge0 worker runs code in isolate box
        ▲                                                                         │
        └──────────── results (stdout, stderr, time, memory, status) ◄────────────┘
```
1. We **POST** the code and each test's stdin to Judge0. It answers immediately with a **token** (a ticket number).
2. We **GET** the result with that token until the status isn't "In Queue" or "Processing" any more.
3. We turn Judge0's status into one of **our** 7 statuses and store one row per test.

We send everything **base64-encoded**, a safe text form, so odd characters in student output can't break the request.

### Why the Flask request never runs code
This rule matters more in US-20, but it shapes US-21. Running all hidden tests can take several seconds, and with 30 students submitting at once the website would freeze. So the code we write in US-21 is a **service**, a plain Python function that the background **worker** (US-20) will call. In US-21 we build and test that function. The worker that calls it comes later.

### The limits and what each one stops
| Limit | Judge0 setting | Our default | Stops |
|---|---|---|---|
| CPU time | `cpu_time_limit` | 2 s | Heavy loops that use the CPU |
| Wall time | `wall_time_limit` | 5 s | Code that sleeps or waits forever (`time.sleep(999)`, `input()` with no input) |
| Memory | `memory_limit` (KB) | 128 MB | `x = [0] * 10**10` |
| Processes/threads | `max_processes_and_or_threads` | 30 | **Fork bombs** |
| File size | `max_file_size` | 1 MB | Writing huge files |
| Network | `enable_network` = false, `ALLOW_ENABLE_NETWORK=false` | Off | Downloading answers, attacking other machines |

All of these go in **our** `config.py` / `.env`, so we can tune them without changing code.

### Our 7 statuses and how Judge0's statuses map to them
Judge0 returns a status ID. We turn it into exactly one of ours:

| Judge0 status | Our status |
|---|---|
| 3 Accepted (program finished OK) | **Accepted** if the output matches the expected output (ignoring trailing whitespace), otherwise **Wrong Answer** |
| 5 Time Limit Exceeded | **Time Limit** |
| 6 Compilation Error | **Compile Error** |
| 7–12 Runtime Error (crash, signal, non-zero exit) | **Runtime Error**. If memory used ≥ the limit, or stderr contains `MemoryError`, it's **Memory Limit** instead. If stderr contains `SyntaxError` or `IndentationError`, it's **Compile Error** instead. |
| 13 Internal Error, 14 Exec Format Error, anything unknown, or Judge0 not answering in time | **Internal Error** (never scored as 0; retried and flagged in US-22) |

Two things to know about this mapping:
- **Python isn't compiled**, so a syntax error usually comes back from Judge0 as a runtime error (exit code 1) with `SyntaxError` in stderr. That's why we check stderr.
- **Judge0 has no separate "Memory Limit" status.** Running out of memory shows up as a runtime error, so we detect it ourselves.

We **don't** send `expected_output` to Judge0. We compare the output ourselves, so the "ignore trailing whitespace" rule stays in our own code. That keeps the rule in one place, which matters for US-22 too.

---

## Part 2 – What we build, file by file

**Before writing code** I'll read `app/__init__.py`, `app/database.py`, `app/models/base_model.py`, `pytest.ini` and `.gitignore`, so that every new file matches what's already there. That's read-only, but I'll ask you first.

### A. Judge0 setup (infrastructure)
| File | What it is |
|---|---|
| `judge0/docker-compose.yml` | Official Judge0 compose file from the latest release, changed so the port is published **only on `127.0.0.1:2358`** (nothing outside your laptop or the server can reach it) |
| `judge0/judge0.conf.example` | Judge0 settings with our safe values: network off and locked, limits, and an `AUTHN_TOKEN` (a password our app sends in the `X-Auth-Token` header). Contains no real passwords. |
| `judge0/README.md` | Short guide: copy the example to `judge0.conf`, fill in the passwords, `docker compose up -d`, and how to check it's working |
| `.gitignore` (edit) | Add `judge0/judge0.conf` so real passwords are never committed |

### B. Settings
| File | Change |
|---|---|
| `.env.example` | Add `JUDGE0_AUTH_TOKEN`, `JUDGE0_PYTHON_LANGUAGE_ID`, `JUDGE0_CPU_TIME_LIMIT`, `JUDGE0_WALL_TIME_LIMIT`, `JUDGE0_MEMORY_LIMIT_KB`, `JUDGE0_MAX_PROCESSES`, `JUDGE0_TIMEOUT_SECONDS` |
| `config.py` | Read those, with the safe defaults from the limits table |

`JUDGE0_PYTHON_LANGUAGE_ID` is the number Judge0 uses for Python 3. It depends on the Judge0 version, so we **look it up** from `GET /languages` once Judge0 is running and put it in `.env` instead of guessing.

### C. The service code (the core of the story)
| File | What it does |
|---|---|
| `app/services/__init__.py` | Makes `services` a package |
| `app/services/judge0_client.py` | **Only talks HTTP to Judge0.** `submit_batch(code, stdins, limits) -> tokens`, `get_batch(tokens) -> raw results`, `languages()`, `is_alive()`. Adds the auth header, base64 encode/decode, timeouts. Raises `Judge0Unavailable` if Judge0 is down, so the caller can keep the submission queued (needed later in US-22). |
| `app/services/sandbox.py` | **The function the worker will call:** `run_tests(code, tests) -> list[TestRunResult]`. Sends all tests in one batch, polls until finished (with a maximum wait), maps statuses using the table above, compares output ignoring trailing whitespace, and truncates very long stdout/stderr (for example 64 KB) so one student can't fill the database. |
| `TestRunResult` (in `sandbox.py`) | A small dataclass: `test_case_id, status, stdout, stderr, time_ms, memory_kb, judge0_token`. This is exactly one future result row. |
| `scripts/check_judge0.py` | Run `python -m scripts.check_judge0`. Prints whether Judge0 is reachable, lists the Python language IDs, and runs `print("hello")` once. It's the first thing a teammate runs to check their Judge0 setup. |

### D. Storing one row per test (acceptance criterion 4) – the honest part
Results belong to a **submission** (US-20, Sprint 3) and a **test case** (US-05, blocked by the schema decision). Neither table exists yet, so:
- **Now:** `run_tests()` returns one `TestRunResult` per test, with exactly the fields the row needs, and tests prove that.
- **After the schema decision:** add a `test_results` table to `database/schema.sql`: `id, submission_id, test_case_id, status (ENUM of our 7), stdout, stderr, time_ms, memory_kb, judge0_token, created_at`. Also add `app/models/test_result.py` with `TestResult.create_many(submission_id, results)`.
- Tell the team in the PR description that this part is done as soon as the `submissions` and `test_cases` tables exist.

### E. Tests
| File | What it proves | Needs Judge0 running? |
|---|---|---|
| `tests/test_sandbox_unit.py` | Status mapping for every Judge0 status, Memory Limit detection, SyntaxError → Compile Error, trailing whitespace ignored, long output truncated, Judge0 down → `Judge0Unavailable`, one result per test. HTTP is **faked with `unittest.mock`**. | No, runs on everyone's laptop |
| `tests/test_sandbox_judge0.py` | The real thing (acceptance criteria 1–3): `while True: pass` → Time Limit · fork bomb (`os.fork()` in a loop) → killed (not Accepted) **and a normal program run straight after is still Accepted** · `urllib.request.urlopen("http://example.com")` → fails (no network) · `bytearray(512 MB)` → Memory Limit · `print(input())` → Accepted | Yes. Marked `@pytest.mark.judge0` and **skipped automatically** if Judge0 isn't running |
| `pytest.ini` (edit) | Register the `judge0` marker | |

How to run them:
- `pytest` runs everything, and skips the Judge0 tests if Judge0 isn't running
- `pytest -m judge0` runs only the real sandbox tests
- `pytest tests/test_sandbox_unit.py::test_name` runs one test

### F. Frontend (US-21-frontend, Dilkash/Prashna, 1 h)
- `app/templates/partials/_test_result.html`: a small reusable block showing a status badge (colour per status), time (ms), memory (KB), and stdout/stderr in an **escaped** `<pre>`. It will be reused in US-15 (Run) and US-23 (Review).
- Status badge styles in `app/static/css/app.css`.

---

## Part 3 – Step-by-step order of work

| # | Step | Time | Commit message (on `US-21-backend`) |
|---|---|---|---|
| 0 | **Checks:** Docker Desktop installed and running, WSL 2 on, branches up to date with `dev` | 0.5 h | – |
| 1 | Get Judge0 running locally (`judge0/` folder, `.gitignore`), confirm with `curl http://127.0.0.1:2358/languages` | 1.5 h | `US-21: Judge0 docker setup with network off and localhost-only port` |
| 2 | Settings in `.env.example` and `config.py` | 0.5 h | `US-21: Judge0 settings and limits in config` |
| 3 | `judge0_client.py` and `scripts/check_judge0.py` | 1.5 h | `US-21: Judge0 HTTP client and health check script` |
| 4 | `sandbox.py`: `run_tests`, status mapping, output comparison | 2 h | `US-21: run code against tests in Judge0 with status mapping` |
| 5 | Unit tests (mocked) | 1 h | `US-21: unit tests for status mapping and Judge0 errors` |
| 6 | Real sandbox tests (infinite loop, fork bomb, network, memory) | 1 h | `US-21: sandbox tests for limits, fork bomb and network` |
| 7 | Update the setup guide and PR | 0.5 h | `US-21: Judge0 setup steps` |
| (later) | `test_results` table and model, once the schema is decided | ~0.5 h | `US-21: test_results table and model` |

Testers (Basant, Ellie, 3 h): run the step 6 tests on their own machines, try their own nasty programs (for example `import os; os.system("rm -rf /")`, reading `/etc/passwd`, `sleep`, a huge print loop), and record the results in Trello.

Merging: `US-21-backend` → `US-21` and `US-21-frontend` → `US-21` (PRs), then `US-21` → `dev`.

---

## Part 4 – Risks (read this before starting)

1. **Judge0 on Windows is the biggest risk.** Judge0's sandbox tool (isolate) in v1.13.x needs **cgroup v1**, a Linux feature. Docker Desktop on Windows runs a Linux VM (WSL 2) that uses cgroup v2 by default, and Judge0 then fails on every run (Internal Error, or "No such file or directory … /box/script.py"). The usual fix is a setting in `%UserProfile%\.wslconfig` (`kernelCommandLine = systemd.unified_cgroup_hierarchy=0`) followed by `wsl --shutdown`. It doesn't work on every WSL version. **If it fails after about an hour, stop.** Run Judge0 on a Linux machine instead (a teammate's laptop, a lab PC or a small Linux VM/cloud server) and point `JUDGE0_URL` at it. Our code doesn't change at all, only `.env`. First we'll check which is the latest Judge0 release and whether it still needs cgroup v1.
2. **Judge0 needs `privileged: true`** in docker-compose. This is normal for Judge0, which needs it to build its sandboxes. It's another reason never to open port 2358 to the internet: localhost only, plus the auth token.
3. **Overlap with US-20 and US-22.** US-21 only *runs and maps* the results. Queueing (US-20) and scoring and retries (US-22) build on top of it. The `Judge0Unavailable` exception and the "Internal Error is never 0" mapping are there so those stories slot in cleanly.
4. **Shared backend.** Check with Sulav that he isn't building the same thing on `US-21-backend`.

---

## Part 5 – How we'll work (your rules)

- I **don't create, edit or commit anything inside the repo**. For each step I'll give you the exact file contents and commands, explain them, and you create the files, run the commands and commit.
- If it's easier, I can write the new files into a **staging folder outside the repo** (`Final Project/US-21_staging/`) with the same folder layout, and you copy them in and review them with `git diff` before committing.
- I ask before every command, including read-only ones.

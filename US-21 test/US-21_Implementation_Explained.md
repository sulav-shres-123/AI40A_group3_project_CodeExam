# US-21 Isolated Execution: Everything Explained

**What this is:** a complete walkthrough of the US-21 work done on 29 Nov 2026: what was built, why, how every part works, how to run and test it, what went wrong, and what's left.
**Where the code is:** `AI40A_group3_project_CodeExam/` on branch `US-21-backend`, as **uncommitted changes**. Section 13 shows how to commit them.
**Related files (outside the repo):** `US-21_Isolated_Execution_Plan.md` (the original plan), `Github_Guide.md` (everyday Git).

---

## Contents

1. [The story in one minute](#1-the-story-in-one-minute)
2. [The big ideas (sandbox, Judge0, Docker, cgroups)](#2-the-big-ideas)
3. [How it all fits together](#3-how-it-all-fits-together)
4. [What happens when code is run, step by step](#4-what-happens-when-code-is-run-step-by-step)
5. [Every file, one by one](#5-every-file-one-by-one)
6. [The limits and what each one stops](#6-the-limits-and-what-each-one-stops)
7. [Our 7 statuses and how they're decided](#7-our-7-statuses-and-how-theyre-decided)
8. [Security: what protects what](#8-security-what-protects-what)
9. [The tests and what each group proves](#9-the-tests)
10. [The Sandbox check page (frontend)](#10-the-sandbox-check-page-frontend)
11. [The Windows problem (cgroup v1) and how to fix it](#11-the-windows-problem-cgroup-v1)
12. [How to run everything](#12-how-to-run-everything)
13. [How to commit it (backend and frontend branches)](#13-how-to-commit-it)
14. [Acceptance criteria: done, partly done, waiting](#14-acceptance-criteria)
15. [What later stories build on this](#15-what-later-stories-build-on-this)
16. [Decisions made and why](#16-decisions-made-and-why)
17. [Things changed outside the repo](#17-things-changed-outside-the-repo)
18. [Questions you might be asked (and answers)](#18-questions-you-might-be-asked)
19. [Glossary](#19-glossary)

---

## 1. The story in one minute

> **US-21:** *As the system, I want each submission run against all hidden tests in an isolated sandbox so that malicious code cannot harm the server or other students.*

Students write Python and we have to **run it** to grade it. Running unknown code is dangerous, so we never run it on our own server. We send it to **Judge0**, a sandbox program running in **Docker**, which runs it inside a locked box with no internet and strict limits, then tells us what happened.

What was built:
- **The sandbox setup** (`judge0/`): Judge0 configured safely.
- **The service code** (`app/services/`): Python that sends code to Judge0, collects the results and turns them into our 7 statuses.
- **A health-check script** (`scripts/check_judge0.py`).
- **A reusable result display** and an **admin "Sandbox check" page** (frontend).
- **68 new tests** (40 unit tests with a fake Judge0, 10 tests against the real Judge0, 18 page tests).

What's not working yet: on this Windows laptop, Judge0 can't build its sandbox (section 11). It needs a Linux machine. **The code doesn't need to change for that, only a setting.**

---

## 2. The big ideas

### 2.1 Why we can't just run student code
If our Flask server ran a student's code directly (with `exec()` or `subprocess`), one student could:

| Attack | Example | What would happen |
|---|---|---|
| Delete or read files | `os.remove(...)`, `open(".env").read()` | Steal the database password, wreck the server |
| Freeze the server | `while True: pass` | Website stops answering for everyone |
| Fork bomb | `while True: os.fork()` | Copies itself until the machine runs out of processes and crashes |
| Eat all memory | `x = [0] * 10**10` | Server runs out of RAM |
| Use the internet | `urllib.request.urlopen(...)` | Download answers, attack other machines |
| Fill the disk | Write a 50 GB file | Server can't save anything |

### 2.2 What a sandbox is
A **sandbox** is a locked box for running untrusted code. Inside it the program:
- sees **none of our files**, only its own empty folder,
- has **no network** at all,
- gets a **small amount** of CPU time, real time, memory, processes and disk.

If it breaks a limit, the box **kills it**. Nothing outside the box is affected.

### 2.3 What Judge0 is
**Judge0** is a free, open-source "online judge" used by coding-contest sites. You send it code + input (stdin) over HTTP, and it runs the code in a sandbox (using a Linux tool called **isolate**) and returns stdout, stderr, time used, memory used and a status.
- **Self-hosted** means we run our own copy, not the paid online API. Student code never leaves our machine, and there's no bill.
- Version used: **1.13.1** (April 2024), which is still the newest release.

### 2.4 What Docker and docker-compose are
Judge0 is really **four programs**: an API server, worker processes that run the code, a Postgres database and Redis (its queue). Installing them by hand is painful.
- **Docker** packages each program into a **container**, like a tiny pre-configured computer.
- **docker-compose** starts all four together from one file: `docker compose up -d`.

> **Not our database.** Judge0's Postgres is internal to Judge0 and hidden in Docker. **Our app still uses MySQL 8** for everything. This doesn't conflict with the module's MySQL requirement.

### 2.5 What cgroups are (needed for section 11)
**cgroups** ("control groups") are the Linux kernel feature that limits how much CPU and memory a group of processes may use. Sandboxes like isolate depend on them. There are two versions:
- **cgroup v1:** the old layout. **Judge0 1.13.1 requires this.**
- **cgroup v2:** the new layout, used by modern Linux and Docker Desktop on Windows.

That mismatch is why the sandbox fails on this laptop.

---

## 3. How it all fits together

```
┌──────────────────────────── our Flask app (Python) ─────────────────────────────┐
│                                                                                  │
│  Admin "Sandbox check" page          Grading worker (US-20, later)               │
│  app/controllers/admin_controller.py      worker/...                             │
│              │                                 │                                 │
│              └──────────────┬──────────────────┘                                 │
│                             ▼                                                    │
│            app/services/sandbox.py   run_tests(code, tests)                      │
│              • batches tests (max 20) • waits for results                        │
│              • maps to our 7 statuses • compares output • truncates              │
│                             │                                                    │
│                             ▼                                                    │
│            app/services/judge0_client.py   (the ONLY code that talks to Judge0)  │
│              • HTTP + auth token • base64 • clear errors                         │
└─────────────────────────────┬────────────────────────────────────────────────────┘
                              │ HTTP on 127.0.0.1:2358 (X-Auth-Token)
                              ▼
┌──────────────────────── Docker: judge0/docker-compose.yml ──────────────────────┐
│  server (API) ──► redis (queue) ──► workers ──► isolate sandbox (runs the code)  │
│                    postgres (Judge0's own records)                               │
└──────────────────────────────────────────────────────────────────────────────────┘
```

**Layers, and why they're separate:**

| Layer | Knows about | Doesn't know about |
|---|---|---|
| `judge0_client.py` | HTTP, Judge0's API, base64, tokens | Our statuses, tests, grading |
| `sandbox.py` | Tests, limits, our 7 statuses, comparing output | HTTP details |
| Pages / worker | Who's asking, what to show or store | How Judge0 works |

If we ever switch Judge0 for something else, only `judge0_client.py` changes.

---

## 4. What happens when code is run, step by step

Example: `run_tests('print(int(input()) * 2)', [TestCase(1, "3\n", "6")])`

1. **Settings are read.** If you didn't pass them, `run_tests` takes the client, language ID (71 = Python 3.8.1), limits and maximum wait from the Flask config, which `config.py` fills from `.env`.
2. **Batching.** Tests are split into groups of at most **20**, Judge0's batch limit.
3. **Submit.** `judge0_client.submit_batch()` sends **one HTTP POST** for the whole group:
   - the code and each test's stdin, **base64-encoded** (a text-safe form, so odd characters can't break the request),
   - our limits (`cpu_time_limit`, `wall_time_limit`, `memory_limit`, `max_processes_and_or_threads`, `max_file_size`),
   - the header `X-Auth-Token: <token>`.

   Judge0 answers straight away with **one token per test**, like a ticket number.
4. **Judge0 works in the background.** It queues the runs in Redis, and a worker runs each one inside an isolate box with our limits.
5. **Wait (polling).** `_wait_for()` asks every 0.5 s with **one HTTP GET** for all the tokens: "are these done?" Status 1 (*In Queue*) or 2 (*Processing*) means not yet. It stops when every run has finished, or when **60 s** (`JUDGE0_MAX_WAIT_SECONDS`) have passed.
6. **Decode.** `get_batch()` turns base64 back into text and returns, per test: status ID, stdout, stderr, compile output, message, time (seconds) and memory (KB).
7. **Map.** `map_status()` turns Judge0's status into **exactly one of our 7** (section 7). For a program that finished normally, it **compares the output with the expected output, ignoring trailing whitespace**.
8. **Package.** `_to_result()` builds a `TestRunResult`: `test_case_id, status, stdout, stderr, time_ms, memory_kb, judge0_token`. Output over 64 KB is cut off and marked `… (output truncated)`.
9. **Return.** You get one result per test, in the same order as the tests. In this example: `status="Accepted"`, `stdout="6\n"`.

**If something goes wrong:**

| Problem | What happens | Why |
|---|---|---|
| Judge0 not running / unreachable / server error | `Judge0Unavailable` is raised | The worker (US-20/22) keeps the submission **queued** and retries later |
| Wrong token | `Judge0Error` with a message saying to check `JUDGE0_AUTH_TOKEN` | A setup mistake, which should be reported clearly |
| Judge0 refuses a run (e.g. wrong language ID) | `Judge0Error` "refused a run" | Same |
| A run still unfinished after 60 s | That test gets **Internal Error** | A system fault: retried and flagged in US-22, **never scored 0** |

---

## 5. Every file, one by one

### 5.1 Backend files (go in the `US-21-backend` commit)

#### `judge0/docker-compose.yml` (new)
The official Judge0 1.13.1 file with **one change**: the port is `127.0.0.1:2358:2358` instead of `2358:2358`. This means **only your own computer** can reach Judge0, not other machines on the Wi-Fi.
- `privileged: true` on server and workers: Judge0 needs it to create isolate boxes. That's another reason never to expose the port.
- Four services: `server`, `workers`, `db` (Judge0's Postgres), `redis`.
- Commands: `docker compose up -d` / `down` / `logs -f workers`.

#### `judge0/judge0.conf.example` (new)
A copy of the official `judge0.conf` (all its explanatory comments kept), with our values filled in:

| Setting | Our value | Why |
|---|---|---|
| `ENABLE_NETWORK` | `false` | Programs can't use the internet |
| `ALLOW_ENABLE_NETWORK` | `false` | **No request can switch the network back on** |
| `AUTHN_TOKEN` | placeholder | Every request must carry this token |
| `CPU_TIME_LIMIT` / `MAX_CPU_TIME_LIMIT` | 2 / 10 s | Default, and the most anyone may ask for |
| `WALL_TIME_LIMIT` / `MAX_…` | 5 / 20 s | Same, for real time |
| `MEMORY_LIMIT` / `MAX_…` | 128000 / 512000 KB | About 128 MB default |
| `MAX_PROCESSES_AND_OR_THREADS` / `MAX_MAX_…` | 30 / 60 | Stops fork bombs |
| `MAX_FILE_SIZE` / `MAX_MAX_…` | 1024 / 4096 KB | Stops disk filling |
| `ENABLE_BATCHED_SUBMISSIONS` / `MAX_SUBMISSION_BATCH_SIZE` | true / 20 | We send tests in batches |
| `ENABLE_WAIT_RESULT` | false | We poll instead of holding a connection open |
| `JUDGE0_TELEMETRY_ENABLE` | false | Judge0 doesn't phone home |
| `REDIS_PASSWORD`, `POSTGRES_PASSWORD` | placeholders | Replaced in your private `judge0.conf` |

#### `judge0/judge0.conf` (created locally, **git-ignored**)
Your real copy, with **random** token and passwords made with Python's `secrets` module. Never committed.

#### `judge0/README.md` (new)
Setup for teammates, how to check it works, and the cgroup v1 troubleshooting with the three fix options.

#### `.gitignore` (changed)
Added `judge0/judge0.conf`, so the real passwords can't be committed by accident.

#### `config.py` (changed)
New settings, each read from `.env` with a safe default:

| Setting | Default | Meaning |
|---|---|---|
| `JUDGE0_URL` | `http://localhost:2358` | Where Judge0 is |
| `JUDGE0_AUTH_TOKEN` | empty | Must equal `AUTHN_TOKEN` in `judge0.conf` |
| `JUDGE0_PYTHON_LANGUAGE_ID` | 71 | Judge0's number for Python 3.8.1 (confirmed by the check script) |
| `JUDGE0_CPU_TIME_LIMIT` | 2 | Seconds of CPU per test |
| `JUDGE0_WALL_TIME_LIMIT` | 5 | Seconds of real time per test |
| `JUDGE0_MEMORY_LIMIT_KB` | 128000 | Memory per test |
| `JUDGE0_MAX_PROCESSES` | 30 | Processes/threads per test |
| `JUDGE0_MAX_FILE_SIZE_KB` | 1024 | Biggest file the program may write |
| `JUDGE0_HTTP_TIMEOUT` | 10 | Seconds to wait for one HTTP call |
| `JUDGE0_MAX_WAIT_SECONDS` | 60 | Give up waiting for results after this |

#### `.env.example` (changed)
The same `JUDGE0_*` settings with comments, so teammates know what to put in their `.env`.

#### `pytest.ini` (changed)
Registers the `judge0` test marker, so `pytest -m judge0` runs only the real-sandbox tests.

#### `app/services/__init__.py` (new)
Makes `services` a Python package. "Services" are pieces of work that aren't a page or a database table.

#### `app/services/judge0_client.py` (new): the only code that talks to Judge0
- **`Judge0Error`**: Judge0 answered but refused (setup problem: bad token, bad language).
  **`Judge0Unavailable(Judge0Error)`**: Judge0 couldn't be reached or failed, so the caller keeps work queued. It's a subclass, so `except Judge0Error` catches both.
- **`_encode` / `_decode`**: base64 to and from text. Decoding uses `errors="replace"`, so broken bytes in student output can't crash us.
- **`Judge0Client(base_url, auth_token, timeout, session)`**
  - `from_config(config)` builds one from the Flask settings.
  - `_request()` is the one place every HTTP call goes through. It adds the token and timeout and turns failures into clear errors: no connection gives `Judge0Unavailable`; 401/403 gives `Judge0Error` ("check JUDGE0_AUTH_TOKEN"); 422 gives `Judge0Error`; other 4xx/5xx and non-JSON replies give `Judge0Unavailable`.
  - `about()`, `is_alive()` and `languages()` are health checks.
  - `submit_batch(code, stdins, language_id, limits)` sends up to 20 runs in one POST and returns the tokens in the same order. It refuses more than 20. **It never sends `enable_network`**, because the network is locked off in the config.
  - `get_batch(tokens)` fetches only the fields we need (`RESULT_FIELDS`), decodes them, and converts time to a float in seconds.
- The `session` argument lets tests swap in a fake HTTP session, so no real network is needed.

#### `app/services/sandbox.py` (new): the part the rest of the app uses
- **The 7 status constants** and `STATUSES`.
- **Judge0's status IDs**: 1 In Queue, 2 Processing, 3 Accepted, 4 Wrong Answer, 5 Time Limit, 6 Compilation Error, 7–12 runtime errors, 13 Internal Error, 14 Exec Format Error.
- **`TestCase(id, stdin, expected_output=None)`**: one test. `expected_output=None` means "just run it" (the admin page uses that).
- **`Limits`**: holds the five limits. `from_config()` reads them, and `to_judge0()` renames them to Judge0's field names.
- **`TestRunResult`**: one result, holding exactly the fields a future `test_results` row needs.
- `__test__ = False` on `TestCase` and `TestRunResult` stops pytest mistaking them for test classes, since their names start with "Test".
- **`normalise_output()` / `outputs_match()`**: strip trailing spaces and tabs on every line and blank lines at the end, then compare. Leading spaces still count.
- **`truncate()`**: caps stdout/stderr at 64 KB.
- **`map_status()`**: the rules in section 7.
- **`_to_result()`**: builds a `TestRunResult`. If stderr is empty it falls back to the compile output, or Judge0's message for crashes. Time is converted from seconds to milliseconds.
- **`_wait_for()`**: the polling loop. Takes `sleep` and `clock` arguments so tests can run instantly with fake time.
- **`run_tests(...)`**: the main function (section 4). It needs a Flask app context only when you don't pass the settings in.

#### `scripts/__init__.py` and `scripts/check_judge0.py` (new)
Run `python -m scripts.check_judge0`. It:
1. checks Judge0 is reachable (prints its version),
2. checks the token works and lists the Python language IDs, marking the one we use,
3. runs three programs (hello → **Accepted**, infinite loop → **Time Limit**, network → **Runtime Error**),
4. prints `OK` / `FAIL` per check, with stderr for failures, and points to the README if everything is Internal Error.

It prints plain ASCII (`OK`, `FAIL`, `<-`) because the Windows console can't print ✓ and crashed on it.

#### `tests/test_sandbox_unit.py` and `tests/test_sandbox_judge0.py` (new)
See section 9.

### 5.2 Frontend files (go in the `US-21-frontend` commit)

| File | New/changed | What it does |
|---|---|---|
| `app/templates/partials/_test_result.html` | New | Reusable block: status badge, optional title, time and memory, stdout and stderr in `<pre>`. `show_output = false` hides the output (for hidden tests) |
| `app/templates/admin/sandbox.html` | New | The Sandbox check page (section 10) |
| `app/static/js/sandbox_check.js` | New | The 10 example programs for the dropdown, and Tab inserting 4 spaces in the code box. **Nothing runs in the browser** |
| `app/static/css/app.css` | Changed | Badge colours per status, result card, dark `<pre>` output boxes, page layout |
| `app/controllers/admin_controller.py` | New | Reads the form, validates it (not empty, max 20,000 characters), calls `run_tests`, shows friendly errors |
| `app/routes/admin_routes.py` | New | `/admin/sandbox` (GET and POST), **admins only** (`admin_required`) |
| `app/__init__.py` | Changed | Registers `AdminRoutes` |
| `app/templates/partials/_nav.html` | Changed | Admins see a **Sandbox check** link |
| `app/templates/home.html` | Changed | The admin home placeholder has an **Open Sandbox check** button |
| `tests/test_sandbox_page.py` | New | 18 page tests (section 9) |

---

## 6. The limits and what each one stops

| Limit | Value | Stops | What the student sees |
|---|---|---|---|
| CPU time | 2 s | Heavy endless loops (`while True: pass`) | Time Limit |
| Wall (real) time | 5 s | Code that waits forever (`time.sleep(60)`, `input()` with no input) | Time Limit |
| Memory | 128 MB (address space) | `bytearray(512 MB)`, giant lists | Memory Limit |
| Processes/threads | 30 | Fork bombs | Usually Runtime Error (fork fails) or Time Limit |
| File size | 1 MB | Filling the disk | Runtime Error |
| Network | off, locked | Downloading answers, attacking others | Runtime Error |
| Output kept | 64 KB | A print loop filling our database | Output cut off with a note |
| Wait for Judge0 | 60 s | Our worker hanging forever | Internal Error (retried later, not 0) |

All except the last two are enforced **inside Judge0** for every test. Changing them means editing `.env` only, not code.

---

## 7. Our 7 statuses and how they're decided

Every test result gets **exactly one** of: **Accepted, Wrong Answer, Time Limit, Memory Limit, Compile Error, Runtime Error, Internal Error.**

`map_status()` decides in this order:

| Judge0 says | Extra check | Our status |
|---|---|---|
| 3 Accepted (finished normally) | No expected output given | **Accepted** |
| 3 Accepted | Output matches expected (trailing whitespace ignored) | **Accepted** |
| 3 Accepted | Output differs | **Wrong Answer** |
| 4 Wrong Answer | Only if Judge0 compared it (we never ask it to) | **Wrong Answer** |
| 5 Time Limit Exceeded | — | **Time Limit** |
| 6 Compilation Error | — | **Compile Error** |
| 7–12 runtime errors | stderr has `MemoryError` / `Cannot allocate memory`, or memory used ≥ limit | **Memory Limit** |
| 7–12 runtime errors | Last line is `SyntaxError` / `IndentationError` / `TabError` **and no traceback** | **Compile Error** |
| 7–12 runtime errors | Anything else | **Runtime Error** |
| 13, 14, unknown, or didn't finish in time | — | **Internal Error** |

**Why the extra checks exist:**
- **Judge0 has no "Memory Limit" status.** Running out of memory looks like a crash, so we detect it from stderr or the memory used.
- **Python isn't compiled**, so a syntax error comes back as a crash (exit code 1). The trick: a syntax error **in the student's file** is printed **without** `Traceback (most recent call last)`, while one raised while running (e.g. `eval("1 +")`) **has** a traceback. So only the first counts as a Compile Error.
- **We compare output ourselves**, rather than giving Judge0 the expected output, so the "ignore trailing whitespace" rule lives in one place we control. US-22 reuses it.
- **Internal Error is never a wrong answer.** A system problem must never cost a student marks.

---

## 8. Security: what protects what

| Threat | Protection | Where |
|---|---|---|
| Student code harming the server | It never runs in Flask. Only Judge0's isolate box runs it | Design, `sandbox.py` |
| Internet access from code | `ENABLE_NETWORK=false` **and** `ALLOW_ENABLE_NETWORK=false`; we never send `enable_network` | `judge0.conf`, `judge0_client.py` |
| Runaway CPU, time, memory, processes, disk | Per-test limits | `judge0.conf`, `config.py`, `Limits` |
| Others on the network using our Judge0 | Port published on `127.0.0.1` only | `docker-compose.yml` |
| Anyone calling Judge0's API | `AUTHN_TOKEN` required on every request | `judge0.conf`, `X-Auth-Token` header |
| Passwords leaking to GitHub | `judge0.conf` and `.env` git-ignored; only `.example` files committed | `.gitignore` |
| Student output injecting HTML/JS into pages | Jinja auto-escaping; no `\|safe`; tested with `<script>` output | `_test_result.html`, page test |
| Students seeing hidden test output | `show_output = false` option on the result block; tested | `_test_result.html` |
| Students reaching the sandbox page | `admin_required`: visitors go to login, teachers and students get 403 | `admin_routes.py` |
| Huge output filling the database | 64 KB cap | `truncate()` |
| Judge0 down = students get 0 | `Judge0Unavailable` keeps work queued; unfinished runs are Internal Error, never 0 | `judge0_client.py`, `sandbox.py` |

---

## 9. The tests

Total after US-21: **98 tests** = 30 existing + 68 new. **88 pass, 10 skip** when Judge0 is off.

### 9.1 `tests/test_sandbox_unit.py`: 40 tests, **no Docker needed**
They use a **fake Judge0** (`FakeJudge0`) and a **fake HTTP session** (`FakeSession`), so they're fast and run on every laptop.

| Group | What it proves |
|---|---|
| Output comparison | Trailing spaces and blank lines are ignored; leading spaces and different text are not |
| Status mapping | Every Judge0 status lands on exactly one of our 7; syntax error vs runtime `SyntaxError`; memory detection; 13/14/unknown/None → Internal Error; exactly 7 statuses exist |
| `run_tests` | One result per test **in order** with all fields; limits and language sent; **network never requested**; waits while Judge0 is busy; gives up after max wait with **Internal Error**; batches of 20/20/5 for 45 tests; huge output truncated; no tests means no calls; reads settings from the Flask config |
| `Judge0Client` | Sends the token and base64; returns tokens; decodes results; Judge0 down → `Judge0Unavailable`; 503 → Unavailable; wrong token → clear error; refused run reported; more than 20 runs refused |

### 9.2 `tests/test_sandbox_judge0.py`: 10 tests against the **real** Judge0
Marked `judge0`. A fixture calls `is_alive()` first and **skips** them all if Judge0 isn't running.

| Test | Program | Must be |
|---|---|---|
| Correct program | adds two numbers | Accepted, with time and memory reported |
| Wrong output | `print(6)` expecting 5 | Wrong Answer |
| One result per test | 3 tests | 3 results, in order, all Accepted |
| Infinite loop | `while True: pass` | Time Limit |
| Sleeping | `time.sleep(60)` | Time Limit (wall time) |
| Fork bomb | `os.fork()` loop | Not Accepted, not Internal Error, **and the next run is still Accepted** |
| Network | `urlopen("http://example.com")` | Runtime Error, never prints "connected" |
| Memory | `bytearray(512 MB)` | Memory Limit |
| Syntax error | `print(` | Compile Error |
| Crash | `print(1 / 0)` | Runtime Error |

These are acceptance criteria 1–3 proven for real. **They need a working Judge0** (section 11).

### 9.3 `tests/test_sandbox_page.py`: 18 tests, Judge0 faked
- Visitors are redirected to login; **teachers and students get 403**; admins see the form, the CSRF token, the Judge0 state and the limits.
- "Judge0 is not reachable" is shown when it's down; the nav and home page link to the page.
- Running shows the result block with time and memory; empty expected output means "just run".
- **Each of the 7 statuses has its own badge class.**
- `<script>` in student output is **escaped**.
- Judge0 down on Run → a friendly "Could not run the code" message.
- Empty code is refused **without calling Judge0**.
- `show_output = false` hides the output of hidden tests.

---

## 10. The Sandbox check page (frontend)

**URL:** `/admin/sandbox` · **Who:** admins only · **Log in as:** `admin@codeexam.local` / `admin-pass-123` (dev seed)

**What it shows:**
1. **Intro card:** what the page is for, a green **"Judge0 is running"** or red **"not reachable"** line (with the start command), and the limits in plain words.
2. **Form:**
   - **Try an example** dropdown: adds two numbers, wrong answer, infinite loop, sleeps forever, **fork bomb**, **tries the internet**, 512 MB memory, syntax error, division by zero, reads a server file.
   - **Python code** box (monospace; Tab inserts 4 spaces).
   - **Input (stdin)** and **Expected output (optional)**.
   - **Run in sandbox** button.
3. **Result:** the shared result block with a coloured badge, time, memory, stdout and stderr.

**Why this page exists:**
- The plan asked testers (Basant, Ellie) to try their own nasty programs. This gives them a place to do it without writing code.
- It's the easiest way to see whether Judge0 is set up correctly on a machine.
- It shows off the reusable result block that **Run (US-15)** and **Submission review (US-23)** will use.

**Why it's OK for this page to wait for Judge0 inside a request:** it's admin-only and diagnostic. **Student submissions never work like this.** They are written as "queued" and graded by the background worker (US-20). The page and the code comments both say so.

**Badge colours:** Accepted green · Wrong Answer red · Time/Memory Limit amber · Compile/Runtime Error magenta · Internal Error grey (a system fault, not the student's fault).

---

## 11. The Windows problem (cgroup v1)

### What happened, step by step
1. Docker Desktop was installed but not running, so it was started.
2. `docker info` reported **cgroup v2** (WSL 3.0.5, kernel 6.18).
3. Judge0's images (about 2 GB) were downloaded and started. The API answered.
4. `python -m scripts.check_judge0`:
   - `OK Reachable: Judge0 1.13.1`
   - `OK Token accepted`, with Python **71 = Python (3.8.1)** ✓
   - every program: **Internal Error**, stderr `No such file or directory @ rb_sysopen - /box/script.py`
5. That error is the known sign that **isolate can't create its box without cgroup v1**.
6. **Test for a workaround:** mounting cgroup v1 controllers (`memory`, `cpuacct`, `cpuset`) was tried in a **privileged** container, even with the **host cgroup namespace**. Every mount was **denied**, so this WSL setup blocks cgroup v1 completely.
7. Following the plan ("if it fails after about an hour, stop"), Judge0 was **stopped** (`docker compose down`). The images stay downloaded.

### The good news
- **Our code behaved correctly:** a broken sandbox gave **Internal Error**, never Wrong Answer or 0.
- The check script **diagnosed it** in seconds.
- Everything else works: 88 tests pass, and the real sandbox tests skip themselves.

### How to fix it (also in `judge0/README.md`)
1. **Best:** run Judge0 on a **Linux machine with cgroup v1** (lab PC, a teammate's Linux laptop, a small Ubuntu VM or cloud server). On Ubuntu 22.04+, add `systemd.unified_cgroup_hierarchy=0` to `GRUB_CMDLINE_LINUX` in `/etc/default/grub`, run `sudo update-grub` and reboot. Then set `JUDGE0_URL=http://<that machine>:2358` in our `.env`. **No code changes.** Expose the port only on the local network, never the internet.
2. **Windows only, uncertain on new kernels:** in `%UserProfile%\.wslconfig`:
   ```
   [wsl2]
   kernelCommandLine = cgroup_no_v1=none systemd.unified_cgroup_hierarchy=0
   ```
   then `wsl --shutdown` and restart Docker Desktop. ⚠ This restarts **every** WSL distro, which is why it wasn't done without asking. On this kernel, v1 mounts were blocked anyway.
3. **Don't** use the public hosted Judge0 for real exams: student code would leave our servers.

---

## 12. How to run everything

All commands run in PowerShell, inside `AI40A_group3_project_CodeExam/`, with the venv on (`.\venv\Scripts\Activate.ps1`).

| What | Command |
|---|---|
| All tests | `pytest` → 88 passed, 10 skipped (Judge0 off) |
| Only US-21 unit tests | `pytest tests/test_sandbox_unit.py` |
| Only page tests | `pytest tests/test_sandbox_page.py` |
| Only real sandbox tests | `pytest -m judge0` |
| One test | `pytest tests/test_sandbox_unit.py::test_time_limit` |
| Start Judge0 | `cd judge0` → `docker compose up -d` (Docker Desktop must be running) |
| Stop Judge0 | `cd judge0` → `docker compose down` |
| Judge0 logs | `cd judge0` → `docker compose logs -f workers` |
| Check Judge0 | `python -m scripts.check_judge0` |
| See the page | `python run.py` → log in as admin → **Sandbox check** |
| Use it from Python (worker, later) | `from app.services.sandbox import run_tests, TestCase` inside an app context |

---

## 13. How to commit it

Nothing has been committed or pushed. You're on `US-21-backend` with all changes uncommitted.

```powershell
git push origin US-21          # US-21 was updated to dev locally (21 commits); GitHub needs it too

# 1) Backend commit on US-21-backend
git add .env.example .gitignore config.py pytest.ini app/services scripts judge0 tests/test_sandbox_unit.py tests/test_sandbox_judge0.py
git status                     # the frontend files must still be unstaged
git commit -m "US-21: Judge0 sandbox service, settings and tests"
git push

# 2) Frontend commit on US-21-frontend
git switch -C US-21-frontend   # moves US-21-frontend up to the backend commit; your frontend changes come along
git add -A app tests
git commit -m "US-21: sandbox check page and test result block"
git push -u origin US-21-frontend
```

**Why `git push origin US-21` first:** `US-21` on GitHub is still the old version from before the skeleton. If you open a PR into it without pushing, GitHub would show 21 unrelated commits.

**Why `git switch -C`:** a plain `git switch US-21-frontend` would refuse, because that branch is so old it doesn't contain `app.css` and the other changed files. `-C` resets it to your backend commit (it had no work of its own) and keeps your uncommitted frontend changes.

**Make sure these do NOT appear** in `git status` before committing: `.env`, `judge0/judge0.conf`, `venv/`, `__pycache__`.

**Pull requests:**
1. `US-21-backend` → `US-21`: title `US-21: Judge0 sandbox service, settings and tests`
2. `US-21-frontend` → `US-21` (after #1 is merged, it shows only the frontend commit): title `US-21: Sandbox check page and test result block`
3. `US-21` → `dev`, after the testers have run `pytest -m judge0` on a machine where Judge0 works.

Mention the cgroup v1 situation in the PR descriptions so reviewers know why the Judge0 tests skip on Windows.

---

## 14. Acceptance criteria

| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | Code runs in self-hosted Judge0 with network disabled | 🟡 Built and configured; not yet proven on a working sandbox | `judge0.conf.example`, `docker-compose.yml`, unit test "network never requested", real test `test_network_access_is_blocked` (needs Linux Judge0) |
| 2 | CPU, wall-time and memory limits enforced per test | 🟡 Built; limits sent with every run; not yet proven live | `Limits`, unit test on the sent limits, real tests for loop, sleep and memory |
| 3 | Fork bomb or infinite loop killed without affecting other submissions | 🟡 Tests written; need a working sandbox | `test_fork_bomb_is_stopped_and_the_next_run_is_fine`, `test_infinite_loop_is_killed_by_the_time_limit` |
| 4 | One result row per test with stdout, stderr, time, memory | 🟡 One `TestRunResult` per test with exactly those fields; **database table waiting** | `test_one_result_per_test_in_order_with_all_fields`; the `test_results` table needs `submissions` (US-20) and `test_cases` (US-05), both blocked by the schema decision |

**To finish US-21:**
1. Get Judge0 running on a cgroup v1 Linux machine, then run `pytest -m judge0` → criteria 1–3 ✅
2. After the schema decision: add the `test_results` table and `TestResult.create_many()` → criterion 4 ✅

---

## 15. What later stories build on this

| Story | Uses |
|---|---|
| **US-15 Run sample tests** | `run_tests()` with sample tests only; `_test_result.html` per test; hidden tests shown as a count |
| **US-20 Queue submission** | The worker calls `run_tests()` for queued submissions; catches `Judge0Unavailable` to keep them queued |
| **US-22 Partial credit** | The 7 statuses; score = tests Accepted ÷ total × points; Internal Error retried and flagged, never 0 |
| **US-23 Submission review** | `_test_result.html` with input, expected and actual output side by side |
| **US-30 Practice mode** | Same `run_tests()`, no timer |
| **US-35/36 AI hints** | Not related, and must never be wired into the exam pages |

---

## 16. Decisions made and why

| Decision | Alternative | Why |
|---|---|---|
| Self-hosted Judge0 in Docker | Hosted Judge0 API, or our own sandbox | Code stays on our machine; no bill; proven sandbox; in the proposal |
| Port on `127.0.0.1` only | Official `2358:2358` (all interfaces) | Judge0 runs privileged; nothing else should reach it |
| `ALLOW_ENABLE_NETWORK=false` as well as `ENABLE_NETWORK=false` | Only the second | Otherwise a request could turn the network on |
| Auth token on Judge0 | No auth (Judge0 default) | Defence in depth if the port is ever exposed |
| Batches of 20 + polling | One request per test, or Judge0's "wait" mode | Fewer HTTP calls; doesn't hold connections open; Judge0's batch limit is 20 |
| Compare output ourselves | Send `expected_output` to Judge0 | The trailing-whitespace rule lives in our code, shared with US-22 |
| Detect Memory Limit and Python syntax errors ourselves | Use Judge0's status as is | Judge0 has no memory status; Python syntax errors look like crashes |
| Two error types (`Judge0Error`, `Judge0Unavailable`) | One generic error | "Down, retry later" and "misconfigured, fix it" need different handling |
| Language ID in config (71) | Hard-coded | Differs between Judge0 versions; confirmed with the check script |
| Real-Judge0 tests skip when it's off | Always run them | `pytest` stays green on laptops without Docker or with cgroup v2 |
| Fake Judge0 for unit tests | Only real tests | Fast and runs everywhere; tests edge cases (timeouts, batching) that are hard to trigger for real |
| Admin Sandbox check page | No frontend, or a student-facing page | Testers can try attacks; easy setup check; students never run code from a request |
| Stopped trying after the cgroup test | Changing system-wide WSL settings | The plan's time box; that change restarts every WSL distro and was unlikely to work on this kernel |
| Results not saved to MySQL yet | Inventing a table now | Its foreign keys depend on the undecided schema (README §10 vs ERD) |

---

## 17. Things changed outside the repo

| Change | Where | Undo |
|---|---|---|
| Added `JUDGE0_AUTH_TOKEN=…` (random) | Your `.env` (git-ignored) | Delete the line |
| Created `judge0/judge0.conf` with random passwords | Repo folder, git-ignored | Delete the file |
| Started Docker Desktop | Windows | Quit it from the tray |
| Downloaded Judge0, Postgres and Redis images (about 2 GB) | Docker Desktop | `docker image rm judge0/judge0:1.13.1 postgres:16.2 redis:7.2.4` |
| Judge0 data volume `judge0_data` | Docker Desktop | `docker volume rm judge0_data` |
| Added the run and test commands | `Final Project/CLAUDE.md` | — |
| Fast-forwarded local `US-21` and `US-21-backend` to `dev` | Local git only | — |

Removed afterwards: the temporary `alpine` test image and the downloaded release zip.

---

## 18. Questions you might be asked

**"Does Flask run student code?"**
No. Flask never runs it. Judge0's isolate sandbox does. Student submissions will be queued and graded by a background worker (US-20). Only the admin diagnostic page waits for Judge0 inside a request.

**"What stops a fork bomb?"**
`max_processes_and_or_threads = 30`. The sandbox refuses new processes past that, and the CPU and wall-time limits end it. The real test also checks the **next** program still runs fine.

**"How do you know the network is really off?"**
It's off by default and locked (`ALLOW_ENABLE_NETWORK=false`), and we never ask for it. A real test tries `urlopen` and must fail. A unit test checks we never send `enable_network`.

**"What if Judge0 crashes during an exam?"**
The client raises `Judge0Unavailable`, the worker keeps the submission queued and retries, and nothing is scored. If a run never finishes, it's an Internal Error, which is flagged and never 0 (US-22).

**"Why do the Judge0 tests skip?"**
Judge0 isn't running, or this Windows machine can't run its sandbox (cgroup v2). They run on a Linux machine with cgroup v1.

**"Why Python 3.8 and not 3.12?"**
Judge0 CE 1.13.1 ships Python 3.8.1 (ID 71). Newer Pythons are only in "Judge0 Extra CE". The ID is a setting, so it can change later.

**"Can a student see hidden test output?"**
Not through this code. The result block has `show_output = false` for hidden tests, and a test proves the output is hidden. US-15 must use it that way.

**"Why base64?"**
Student output can contain any bytes. base64 turns them into safe text for the JSON request and reply, and we decode them with "replace" so nothing can crash.

---

## 19. Glossary

| Word | Meaning |
|---|---|
| **Sandbox** | A locked box that runs untrusted code with no access to anything else |
| **Judge0** | Open-source code-running service with a sandbox; we self-host version 1.13.1 |
| **isolate** | The Linux tool inside Judge0 that builds each sandbox |
| **Docker / container** | A packaged, isolated program with everything it needs |
| **docker-compose** | Starts several containers together from one YAML file |
| **cgroups (v1/v2)** | Linux kernel feature that limits CPU and memory; Judge0 1.13.1 needs v1 |
| **WSL 2** | Windows Subsystem for Linux: the Linux VM Docker Desktop uses on Windows |
| **Token (Judge0 run)** | Ticket number Judge0 returns for each run; used to fetch its result |
| **Auth token** | Password-like value sent in `X-Auth-Token` on every request to Judge0 |
| **base64** | A way to write any bytes as plain letters and digits |
| **Polling** | Asking repeatedly "is it done yet?" every half second |
| **Batch** | Several runs sent in one request (max 20) |
| **stdin / stdout / stderr** | The program's input, normal output, and error output |
| **CPU time vs wall time** | Time actually computing vs time on the clock (includes sleeping/waiting) |
| **Fork bomb** | A program that copies itself endlessly to exhaust the machine |
| **Internal Error** | Our status for a system fault; never the student's fault, never scored 0 |
| **Fake / mock** | A stand-in object used in tests so they don't need the real Judge0 |
| **Fixture (pytest)** | Shared setup for tests (e.g. `app`, `client`, `judge0`) |
| **Marker (pytest)** | A label like `judge0` so you can run or skip a group of tests |
| **App context** | Flask's "which app am I in" state; needed to read `current_app.config` |

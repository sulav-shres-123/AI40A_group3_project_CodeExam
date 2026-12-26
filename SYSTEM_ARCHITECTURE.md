# CodeExam — System Architecture & Design

**Document status:** Design record for the built system  
**Project:** CodeExam — browser-based coding exam & learning platform  
**Team:** Six-person team, Integrated Project (~21 weeks)  
**Date:** 26 December 2026

---

## 1. Executive summary

CodeExam replaces handwritten, on-paper coding exams with a browser-based platform where students write real Python code in a stripped-down editor, submit it, and have it executed and graded automatically in an isolated sandbox against hidden test cases. Teachers author exams, review results, override scores, and export grades. Outside of exams, the same platform runs a formative learning pillar: untimed practice mode, teacher-assigned homework, student-authored practice questions, class discussion boards, and an AI assistant that gives hints rather than answers.

**Stack:** Python 3 · Flask 3 · Jinja2 · MySQL 8 · PyMySQL (hand-written SQL, no ORM) · self-hosted Judge0 · OpenRouter (AI hints) · Docker / docker-compose · plain CSS/JS + Monaco editor · pytest.

**Core design principle:** Flask never executes student code itself. The web process writes a submission row and returns; a separate grading worker picks it up and calls Judge0. This keeps the exam responsive under burst load and makes execution failures recoverable.

**Second core principle:** AI never acts autonomously. The hint assistant gives Socratic hints only (practice/homework, never during an active exam), and similarity detection is advisory evidence for a teacher — never a grade-changing verdict.

---

## 2. Goals & scope

### 2.1 What we build

| Pillar | Capabilities |
|--------|--------------|
| **Exam platform (summative, timed, locked down)** | Teacher authors exams/questions with visible + hidden test cases; students take timed exams in a locked-down Monaco editor with run-against-visible-tests, auto-save, server-authoritative countdown and auto-submit; submissions are queued and graded through Judge0 with partial credit; teachers review, override and export grades; teacher instructions and tab-switch warnings per exam; extra-time accommodations set before start |
| **Learning platform (formative, untimed)** | Practice mode, teacher-assigned homework, student-authored questions (teacher-moderated with pending/approved/rejected workflow), class discussion board (with one-level replies and edit tracking), AI hint assistant (practice/homework only, never during an active exam, rate-limited per student) |
| **Integrity & plagiarism (stretch, now built)** | Local token-based code similarity detection across submissions for a question; flagged pairs shown to a teacher for review; review decisions (dismissed/follow_up) recorded; nothing changes a grade automatically |

### 2.2 What we deliberately do not build

- **No webcam snapshots** — biometric data collected by students, no institutional data-protection agreement, minimal security value (see README §15).
- **No multi-language support** — Python only. Each extra language multiplies execution images, limits and edge cases.
- **No lockdown browser** — cannot be done properly from a web page; claiming it would be dishonest.
- **No autonomous AI consequences** — no AI hint or similarity signal may change a grade, reject a submission, or lock out a student without an explicit teacher decision recorded against it. Similarity detection is advisory only; hints never include solutions.

### 2.3 What is in scope for this document

This document describes the system as built: architecture, components, data model, API surface, security model, exam state machine, grading pipeline, deployment, and testing strategy. It is the authoritative design record referenced by `README.md`, `AGENTS.md`, and the 67 functional requirements (README §6).

---

## 3. System context

```
┌─────────────────────────────────────────────────────────────────────┐
│                      EXTERNAL ACTORS                                │
│  ┌──────────┐  ┌────────────┐  ┌──────────┐  ┌───────────────────┐  │
│  │ Student  │  │   Teacher  │  │   Admin  │  │ Grading Worker    │  │
│  └────┬─────┘  └─────┬──────┘  └────┬─────┘  └─────────┬──────────┘  │
│       │              │              │                   │             │
│       └──────────────┴──────────────┴─────────────────┘             │
│                       HTTPS / HTTP                                   │
└──────────────────────────────┬──────────────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────────────┐
│                      CODEEXAM WEB APP (Flask, gunicorn)             │
│  ┌─────────────┐  ┌──────────────────┐  ┌───────────────────────┐   │
│  │ Page routes │  │ API routes (/api)│  │ Auth / sessions / CSRF│   │
│  │  (Jinja)    │  │   (JSON)         │  │   (Flask-Login, WTForms)│   │
│  └──────┬──────┘  └────────┬─────────┘  └───────────┬───────────┘   │
│         │                  │                         │               │
│         └──────────────────┴─────────────────────────┘               │
│                           │                                          │
│                   ┌────────▼────────┐   ┌─────────▼──────────────┐   │
│                   │   MySQL 8       │   │   Judge0 (self-hosted) │   │
│                   │   20+ tables    │   │   isolated sandbox     │   │
│                   │   (UTC clocks)  │   │   CPU/mem/network limits│  │
│                   └─────────────────┘   └────────────────────────┘   │
│                              OpenRouter (AI hints, outbound HTTPS)   │
└─────────────────────────────────────────────────────────────────────┘
```

### 3.1 Actors

| Actor | Role | Primary capabilities |
|-------|------|----------------------|
| Student | Logged-in learner | Take exams, run against visible tests, auto-save, submit, practise, do homework, author practice questions, post to discussion, ask AI for hints |
| Teacher | Course staff | Author exams and questions, assign exams to classes, publish/schedule, grant time extensions, monitor live, review submissions, override grades, export CSV, manage classes, moderate practice questions |
| Admin | System staff | Create/manage users and roles, upload rosters, view audit log, view system health |

### 3.2 External systems

| System | Purpose | Integration |
|--------|---------|-------------|
| Judge0 | Secure code execution in isolated containers | HTTP REST (batch submit + batch poll), base64-encoded I/O |
| OpenRouter | AI hint assistant (US-35) | HTTPS chat/completions; Socratic system prompt strips code blocks >2 lines from replies; API key never logged |
| SMTP / file mailbox | Outgoing email (sign-in details, class notices) | Configurable backend: SMTP in production, `.eml` files in dev, memory in tests |
| Let's Encrypt / Caddy or nginx | TLS termination | Reverse proxy in front of gunicorn |

---

## 4. Functional requirements overview

The system implements 67 functional requirements (documented in `README.md` §6), grouped as:

| Group | Count | Areas |
|-------|-------|-------|
| Teacher — exam authoring | 12 | Create/edit/archive/delete exams, questions, test cases, points, reorder, preview |
| Teacher — delivery | 8 | Roster upload, assign to class, publish/schedule, cancel, extensions, duplicate, copy questions, view exams |
| Student — taking the exam | 12 | Log in, view exams, instructions, start, navigate, write code, run visible tests, see output, auto-save, submit question/exam, countdown/auto-submit |
| Grading | 8 | Queue, isolated execution, partial credit, distinct statuses (compile/runtime/timeout/memory), live progress, regrade, side-by-side review, override |
| Integrity & monitoring | 7 | Tab-switch logging, full-screen logging, paste blocking, live dashboard, per-student flags, integrity report, resume interrupted session |
| Similarity / plagiarism (stretch) | — | Local token-based similarity across submissions for a question; flagged pairs for teacher review; review decisions recorded; advisory only |
| Results & administration | 7 | Results table, CSV export, per-question analytics, user/role management, class management, audit log, system health |
| Learning platform | 8 | Practice mode, filter bank, attempt history, homework assign/complete, student-author questions, approve/reject, discussion board |
| AI features | 5 | Hint requests, auto-read editor state, unreachable from exam, AI-assisted flags, no autonomous consequences |

---

## 5. Non-functional requirements

| Category | Requirement | How it is met |
|----------|-------------|---------------|
| Security | Untrusted code must not compromise the host | Judge0 sandbox: no network, CPU/wall-time/memory/process limits; Flask never executes code |
| Security | Session hijacking / CSRF | HttpOnly, SameSite=Lax cookies; CSRF token on every POST; token tied to login session |
| Security | No account enumeration | Generic login-failure message; redirects to `/login` |
| Security | Role enforcement | `login_required`, `role_required`, `admin_required` decorators; 403 for wrong role |
| Security | AI hint key protection | OpenRouter key read from env only; never written to logs; student code never logged |
| Reliability | No submission is silently lost | Queue-as-table; submissions stay `queued` until graded; `INTERNAL_ERROR` never becomes a zero |
| Reliability | Survive network drop mid-exam | Server-authoritative clock; auto-save snapshots; reconnect restores last saved code, no extra time |
| Performance | 30 students pressing Run within 10 seconds | Queue (not synchronous), per-student rate limit on Run, visible-tests-only for Run, full hidden set only on submit |
| Reliability | AI hint failures degrade gracefully | `HintUnavailable` with student-safe messages; 429 when rate-limited; 503 when OpenRouter down; unfetched hints never counted against the limit |
| Availability | Worker never dies on one bad submission | `try/except` around each grade; one row failing never stops the worker |
| Maintainability | One connection per request, raw parameterised SQL | `Database` wrapper; `%s` params only; `transaction()` supports nested blocks |
| Observability | Audit trail, grading progress, system health | `audit_log` table; per-submission results table; `/api/health`, `/api/queue/status` |
| Deployability | Single VPS via docker-compose | Web app + MySQL + Judge0 on one host; worker as separate container |

---

## 6. Logical architecture (layers)

The code follows a strict layering: **routes → controllers → services → models → database**. A request never reaches the database directly from a route, and a model never handles HTTP.

```
┌─────────────────────────────────────────────────────────────────┐
│                         PRESENTATION LAYER                       │
│  Flask blueprints (app/routes/)                                  │
│  ├─ Page routes   → render_template(...)  (HTML, Jinja)         │
│  └─ API routes    → jsonify(...)          (JSON, /api)          │
│  Route classes wrap controllers with login/role checks            │
└───────────────┬─────────────────────────────────────────────────┘
                │ HTTP request (form POST or JSON fetch)
┌───────────────▼─────────────────────────────────────────────────┐
│                      CONTROLLER LAYER                            │
│  app/controllers/  (subclass BaseController)                     │
│  ├─ Page controllers   render pages, handle forms, redirect      │
│  └─ API controllers    return JSON, validate input, 400/403/404 │
│  Shared: auth, rendering, JSON replies, transactions, audit log │
└───────────────┬─────────────────────────────────────────────────┘
                │ business logic
┌───────────────▼─────────────────────────────────────────────────┐
│                      SERVICE LAYER                                │
│  app/services/                                                     │
│  submissions.py · sessions.py · scoring.py · practice.py ·       │
│  homework.py · roster.py · results.py · judge0_client.py ·       │
│  clock.py · rate_limit.py · auto_submit.py · isolation.py ·      │
│  profile_photo.py · mailer.py · sandbox.py · exam_access.py ·    │
│  ai_hint.py · similarity.py · dashboard_data.py · nav_counts.py ·│
│  timefmt.py · audit_targets.py · practice_questions.py           │
│  Pure logic, no Flask request/response knowledge where possible  │
└───────────────┬─────────────────────────────────────────────────┘
                │ SQL
┌───────────────▼─────────────────────────────────────────────────┐
│                      DATA LAYER                                   │
│  app/models/   (BaseModel subclasses, raw parameterised SQL)     │
│  user.py · exam.py · question.py · test_case.py · submission.py  │
│  submission_result.py · exam_session.py · code_snapshot.py ·     │
│  integrity_event.py · grade_override.py · audit_log.py ·         │
│  school_class.py · homework_*.py · practice_*.py · discussion_post.py
└───────────────┬─────────────────────────────────────────────────┘
                │ PyMySQL
┌───────────────▼─────────────────────────────────────────────────┐
│                     MySQL 8 (one connection per request)          │
│  20 tables, UTC time_zone, InnoDB, foreign keys, CHECK constraints│
└─────────────────────────────────────────────────────────────────┘
```

### 6.1 Layer responsibilities

**Routes (`app/routes/`)** — Thin blueprint wrappers. Each class sets `NAME`, `URL_PREFIX`, `CONTROLLER` and registers URL rules via `self.add(rule, endpoint, view, roles=..., login=...)`. Page blueprints have no prefix; API blueprints are prefixed `/api`. A route class knows only its controller and its URLs.

**Controllers (`app/controllers/`)** — Subclass `BaseController`. Handle the request: read `request.form` or JSON body, validate, call services/models, decide 200/redirect/400/403/404. Page controllers return `render_template(...)`; API controllers return `jsonify(...)`. Never mixed in the same endpoint. `BaseController` provides shared helpers: `render`, `redirect_to`, `ok`/`created`/`error`/`invalid`, `json_body`, `find_or_404`, `find_owned`, `active_session`, `transaction`, `audit`.

**Services (`app/services/`)** — Business logic that is not request handling. Examples:
- `submissions.py` — save answers, submit an exam (server time only, never from the client)
- `sessions.py` — session lifecycle, `require_active_session`
- `scoring.py` — partial credit: `passed / total * points`
- `judge0_client.py` — the only module that talks to Judge0
- `clock.py` — server-authoritative now()
- `rate_limit.py` — per-student Run rate limiting
- `roster.py`, `practice.py`, `homework.py`, `results.py`, `mailer.py`, `profile_photo.py`, `isolation.py`, `sandbox.py`, `exam_access.py`

**Models (`app/models/`)** — One file per table, `BaseModel` subclass. Implement `from_row`, class-level lookups (`find_by_id`, `find_by_email`, `list_all`), `create(...)`, and `to_dict()` with browser-safe fields only (never `password_hash`). SQL is hand-written, parameterised with `%s`, table/column names come from class constants only.

**Database (`app/database.py`)** — `Database` class wrapping PyMySQL, one connection per request stored in Flask `g`. `fetch_one`, `fetch_all`, `execute`, `transaction()` (nested blocks join the outer one), `close`. `init_command="SET time_zone='+00:00'"` guarantees UTC.

---

## 7. Deployment architecture

Everything runs on a single VPS via `docker-compose`:

```
┌─────────────────────────────────────────────────────────────────┐
│                      HOST (VPS, Ubuntu 22.04)                   │
│  ┌─────────────────┐  ┌──────────────┐  ┌─────────────────────┐ │
│  │  Caddy / nginx  │  │   gunicorn   │  │   grading worker    │ │
│  │  (TLS + proxy)  │  │  (Flask WSGI)│  │  (claims + grades)  │ │
│  └────────┬────────┘  └──────┬───────┘  └──────────┬──────────┘ │
│           │                  │                     │              │
│           └──────────────────┴─────────────────────┘              │
│                          ┌──────────┐                             │
│                          │  MySQL 8 │                             │
│                          └────┬─────┘                             │
│                               │                                    │
│                          ┌────▼────────┐                          │
│                          │   Judge0    │                          │
│                          │ (sandboxed) │                          │
│                          └─────────────┘                          │
└─────────────────────────────────────────────────────────────────┘
```

### 7.1 Containers

| Container | Image | Role |
|-----------|-------|------|
| `web` | Python + Flask + gunicorn | Serves page routes and JSON API |
| `worker` | Python (same image, `worker/run.py`) | Claims queued submissions, calls Judge0, writes results |
| `mysql` | MySQL 8 | Application database (`codeexam` / `codeexam_test`) |
| `judge0` | `judge0/judge0` | Self-hosted code execution sandbox |
| `caddy` or `nginx` | Caddy / nginx | TLS termination, reverse proxy to gunicorn |

### 7.2 Networking

- Judge0 is **not exposed to the internet**; only the web app and worker call it over HTTP on the compose network.
- The database is bound to the compose network only (not the host).
- All student-submitted code executes inside Judge0 containers with: no network access, CPU time limit, wall-clock limit, memory limit, max-process limit (fork-bomb protection), max file size.

### 7.3 Sizing (from README §16)

| Item | Spec | Approx. cost |
|------|------|--------------|
| VPS | 2 vCPU, 4 GB RAM, Ubuntu 22.04 | ~5–6 USD/month |
| Domain | optional subdomain | 0–10 USD once |
| TLS | Let's Encrypt via Caddy/nginx | Free |
| **Total for five months** | | **~30 USD, split six ways** |

---

## 8. Data architecture

### 8.1 Entity-relationship summary

The schema lives in `database/schema.sql` with incremental patches in `database/patches/`. All times are stored and compared in UTC (`init_command` sets the session time zone). Emails are normalised to `strip().lower()` on read and write.

**Core tables (20):**

| Table | Purpose | Key relationships |
|-------|---------|-------------------|
| `users` | Students, teachers, admins | `role` ENUM; `active`; `must_change_password`; `profile_photo` |
| `exams` | Exam definitions | `teacher_id → users`; status draft/published/closed/archived |
| `questions` | Exam or practice questions | `exam_id → exams` (NULL for practice-bank questions); `author_id → users`; source teacher/student |
| `test_cases` | Visible/hidden tests with expected output | `question_id → questions`; `is_hidden`, `weight` |
| `classes` | Teaching groups | `teacher_id → users` |
| `class_students` | Class membership many-to-many | `class_id → classes`, `student_id → users` |
| `exam_classes` | Exam assigned to classes | `exam_id → exams`, `class_id → classes` |
| `exam_sessions` | A student's timed exam attempt | `exam_id → exams`, `student_id → users`; server-set `started_at`/`deadline_at`; status active/submitted/expired |
| `code_snapshots` | Append-only auto-save history | `session_id → exam_sessions`, `question_id → questions` |
| `submissions` | Final answers queued for grading | `session_id → exam_sessions`, `question_id → questions`; status queued/running/graded/error |
| `submission_results` | One row per test case per submission | `submission_id → submissions`, `test_case_id → test_cases` |
| `grade_overrides` | Teacher manual score (never replaces auto_score) | `submission_id → submissions`, `teacher_id → users` |
| `integrity_events` | Tab blur, fullscreen exit, paste attempt, reconnect | `session_id → exam_sessions` |
| `audit_log` | Who did what, when | `actor_id → users` |
| `homework_assignments` | Teacher-assigned homework | `teacher_id → users`, `class_id → classes` |
| `homework_questions` | Questions in a homework | `homework_id → homework_assignments`, `question_id → questions` |
| `homework_snapshots` | Homework draft auto-save history | `homework_id`, `student_id`, `question_id` |
| `practice_sets` | Teacher-authored bundles of practice questions | `teacher_id → users`, `class_id → classes` (NULL = all students) |
| `practice_set_questions` | Questions in a practice set | `set_id → practice_sets`, `question_id → questions` |
| `practice_attempts` | Ungraded practice/homework attempts | `student_id → users`, `question_id → questions`, `homework_id → homework_assignments` (NULL) |
| `discussion_posts` | Class discussion board | `class_id → classes`, `author_id → users`, `question_id → questions` (NULL), `parent_id → discussion_posts` (replies), `edited_at` |
| `ai_hints` | One AI hint a student received (US-35) | `student_id → users`, `question_id → questions`, `homework_id → homework_assignments` (NULL); `code_hash`/`code_lines` fingerprint; rate-limited per student |
| `similarity_pairs` | Locally-scored submission pairs for similarity review | `exam_id → exams`, `question_id → questions`, `submission_a_id`/`submission_b_id → submissions`; `local_score`, `flagged`, review decision fields |
| `exam_accommodations` | Extra time set before a student starts (US-09) | `exam_id → exams`, `student_id → users`; `time_multiplier`, `extra_minutes` |

### 8.2 Design points worth defending

1. **Auto-save is its own table (`code_snapshots`).** Snapshots are append-only (INSERT only, never UPDATE), so a student who overwrites good code can be recovered, and a teacher can see how an answer developed over time.
2. **Per-test results are stored individually (`submission_results`).** That makes partial credit explainable — a teacher sees exactly which tests passed or failed and the stdout/stderr for each.
3. **Overrides are separate from auto-scores, never overwriting them.** The automatic result stays visible next to the human decision — an audit trail an exam board would accept.
4. **Practice attempts are a separate table from submissions.** A bug or scope cut in the learning pillar cannot touch exam data. The exam tables would be identical if the learning pillar did not exist at all — that boundary is deliberate.
5. **AI hints and similarity pairs are separate from exam data.** `ai_hints` records hints for practice/homework only; `similarity_pairs` is advisory evidence that never changes a grade. Neither can affect exam scoring.
6. **Similarity is opt-in per exam and per question** (`similarity_enabled` columns). A teacher explicitly turns it on; it is never on by default.

### 8.3 Indexes for the hot paths

- `submissions(status, id)` — the grading queue claim path (`SELECT ... FOR UPDATE SKIP LOCKED`)
- `exam_sessions(exam_id, student_id)` unique — one session per student per exam
- `code_snapshots(session_id, question_id, id)` — restore latest snapshot on reconnect
- `integrity_events(session_id, event_type)` — per-student integrity report
- `practice_attempts(student_id, attempted_at, id)` — attempt history
- `submission_results(submission_id, position)` unique — one result per position
- `ai_hints(student_id, created_at)` — per-student hint rate-limit window
- `similarity_pairs(question_id, snapshot_hash)`, `similarity_pairs(exam_id, question_id, flagged)` — similarity review lists

---

## 9. Application architecture detail

### 9.1 Request lifecycle

```
Browser request
    │
    ▼
Flask app (create_app → _register_routes)
    │
    ├── before_request: load_current_user          (g.user from session)
    ├── before_request: require_password_change    (temp password gate)
    │
    ▼
Route (blueprint) → Controller method
    │  ├─ Page route:  render_template(...)
    │  └─ API route:   jsonify(...)
    │
    │  calls Service layer (business logic)
    │  calls Model layer (raw parameterised SQL)
    │  calls Database (one connection per request, in g)
    │
    ▼
teardown_appcontext: close_db  (rollback uncommitted, close connection)
```

### 9.2 CSRF and auth

- Every POST goes through CSRF protection (`CSRFProtect`). Tests disable it via `WTF_CSRF_ENABLED=False`.
- CSRF token lasts as long as the login session (`WTF_CSRF_TIME_LIMIT = None`) so a student on the exam page for over an hour can still save and submit.
- Session cookie: HttpOnly, SameSite=Lax, Secure in production.
- Login failures return one generic message (no account enumeration).
- After login, `next` redirects only when they start with a single `/` (no `//`, no absolute URLs).
- Deactivated users are logged out immediately at the next request.
- Temporary-password users must set their own password before using the app (gate enforced in `require_password_change`).

### 9.3 Route registration

New blueprints are added by writing a class in `app/routes/` (or `app/routes/api/`) and appending it to the tuple in `_register_routes()` in `app/__init__.py`. Each route class extends `BaseRoutes`, sets `NAME`/`URL_PREFIX`/`CONTROLLER`, and implements `register()` calling `self.add(...)`. The AI hint routes live under `/api/ai` (not `/api/exams` or `/api/sessions`) by design, so they can never be reached from an exam-taking context.

### 9.4 Exam-blocked AI hints

The `POST /api/ai/hint` controller checks `ExamSession.active_for_student(student_id, now)` first: if the student has an active exam session, the request is refused with 403 ("The hint assistant is not available during an exam.") before any other validation. This is enforced in code, not convention.

### 9.5 Worker (grading) architecture

The worker is a plain Python process in the same repository, started as its own container with `python -m worker.run`. It does not serve HTTP.

```
worker/run.py main loop:
  1. create_app()  (same factory, same models/config as the web process)
  2. each tick, inside app.app_context():
     a. finalise_expired()     — mark sessions past their deadline as expired
     b. reclaim_stale()        — rescue submissions claimed but never finished
     c. claim_one()            — SELECT ... FOR UPDATE SKIP LOCKED on submissions.status='queued'
     d. grade(submission_id)   — calls Judge0 per test case, writes submission_results
  3. if nothing claimed, sleep WORKER_POLL_SECONDS; repeat
```

Key decisions:
- **The queue is a MySQL table**, not Redis. `submissions.status = 'queued'` is the queue. Claiming uses `SELECT ... FOR UPDATE SKIP LOCKED` so two workers never grade the same submission. One fewer service to run, and the queue survives a restart.
- **The worker shares the app factory** (`create_app()`), so it uses exactly the same models, config and database settings as the web process — no duplicated configuration.
- One bad submission never stops the worker (`try/except` around each grade).

---

## 10. Exam state machine

```
SESSION                          SUBMISSION
─────────                        ──────────
NOT_STARTED (active)             QUEUED
    │ student starts                     │ worker picks up
    ▼                                    ▼
IN_PROGRESS (active)             RUNNING
    │                                 │ all tests executed
    ├─ student submits ─────────────▶ ▼
    ├─ timer expires (auto-submit) ─▶ GRADED
    ├─ window closes ───────────────▶ │ teacher overrides
    ▼                                 ▼ REVIEWED
SUBMITTED
    │ all questions graded
    ▼
COMPLETE
```

### 10.1 Edge cases and required behaviour

| Situation | Required behaviour |
|-----------|-------------------|
| Network drops mid-exam | Student reconnects into the same session; last auto-saved code restored. **No extra time** — clock ran on the server the whole time |
| Browser crashes / laptop dies | Same as above; auto-save makes this survivable |
| Student closes tab and never returns | At exam window close, session auto-submitted with whatever was saved |
| Timer expires while typing | Server rejects further saves, auto-submits what it has. Client shows expiry, but server decides |
| Extension granted mid-exam | Session deadline recalculated; already-expired sessions can be reopened explicitly |
| Grading queue backs up | Submissions sit `QUEUED`; student sees "submitted, grading in progress"; nothing lost |
| Judge0 down when submission arrives | Submission stays `QUEUED` and is retried; never silently becomes zero |
| Wrong hidden test case | Teacher fixes it and re-runs grading for every submission to that question |
| Two submissions for the same question | Latest counts; earlier ones kept for audit trail |

### 10.2 The invariant that must never be broken

**The timer is server-authoritative.** The browser displays a countdown, but the server holds the real deadline and rejects anything that arrives after it. `started_at` and `deadline_at` are always set by the server (`app/services/clock.py`), never the browser. A client-side timer can be paused with dev tools; if this rule is wrong, every other integrity feature is decoration.

---

## 11. Code execution & grading pipeline

### 11.1 Why Judge0 (not a home-built sandbox)

Running arbitrary, potentially adversarial student code has a large attack surface: fork bombs, infinite loops, memory exhaustion, filesystem access, network access, container escape. Teams without dedicated security experience will get a home-made sandbox wrong. The project self-hosts Judge0 — open source, purpose-built, handles process/memory/time limits, network isolation and cleanup.

### 11.2 How a submission is executed

```
1. Student submits question Q's code
2. API writes submission row, status = QUEUED, returns immediately
3. Grading worker claims the submission (SELECT ... FOR UPDATE SKIP LOCKED)
4. For each test case of Q:
     POST code + stdin to Judge0
     with cpu_time_limit, wall_time_limit, memory_limit, max_processes
     collect stdout, stderr, exit status
     compare stdout to expected output (normalised whitespace)
     write one submission_results row
5. Score = (tests passed / tests total) × question points, rounded to 2 decimals
6. Submission status = GRADED (or ERROR on infrastructure failure)
```

Judge0's limits come from `config.py` (`JUDGE0_CPU_TIME_LIMIT`, `JUDGE0_WALL_TIME_LIMIT`, `JUDGE0_MEMORY_LIMIT_KB`, `JUDGE0_MAX_PROCESSES`, `JUDGE0_MAX_FILE_SIZE_KB`). Network access is switched off in `judge0.conf`.

### 11.3 Result statuses handled distinctly

`ACCEPTED` · `WRONG_ANSWER` · `TIME_LIMIT_EXCEEDED` · `MEMORY_LIMIT_EXCEEDED` · `COMPILE_ERROR` · `RUNTIME_ERROR` · `INTERNAL_ERROR`

`INTERNAL_ERROR` means "our fault — retry, flag for the teacher" — never "the student was wrong." A system fault ends as `status = 'error'` with `auto_score = NULL`, never a silent zero.

### 11.4 Burst-load mitigation

Thirty students may press Run within the same ten seconds at exam start:
- A queue, not synchronous execution, so nothing is dropped
- Per-student rate limit on Run (`RUN_LIMIT_PER_MINUTE`, default 10/min)
- Run executes only visible sample tests; the full hidden set runs only on submit
- A load test (30 concurrent submissions) records queue depth and latency

---

## 12. Security architecture

### 12.1 Threat model and controls

| Threat | Control |
|--------|---------|
| Malicious student code | Judge0 sandbox: no network, CPU/wall/memory/process limits; Flask never executes code |
| Session hijacking | HttpOnly, SameSite=Lax cookies; Secure in production |
| CSRF | Flask-WTF `CSRFProtect` on every POST; token tied to login session |
| Account enumeration | Single generic login-failure message |
| Open redirect | `next` must start with a single `/` |
| Privilege escalation | `role_required` / `admin_required` decorators; server-side role checks |
| Client-set deadlines/scores/roles | Never trusted; recomputed server-side (`clock.py`, scoring service) |
| XSS in user content | Jinja auto-escape; no `|safe` on user-provided content |
| Secrets in code | `.env` via `config.py`/`python-dotenv`; `SECRET_KEY` required, `create_app()` fails loudly without it |
| State-changing GET | Logout and state-changing actions are POST only |

### 12.2 Integrity features (honest limitations)

| Feature | What it does | Honest limitation |
|---------|-------------|-------------------|
| Tab-switch logging | Records focus loss with timestamps | Cannot see what was switched to; a second device defeats it |
| Full-screen logging | Logs every exit from full-screen | Student can decline; it is a signal, not a lock |
| Paste blocking | Blocks paste into editor, logs attempts | Retyping from another window works |
| Right-click / dev-tools blocking | Raises effort slightly | Trivially bypassed |
| Similarity detection | Local token-based comparison of submissions for a question; flagged pairs shown to teacher | Advisory only; `similarity_enabled` opt-in per exam/question; review decisions (dismissed/follow_up) recorded; never changes a grade |
| AI hint assistant | Socratic hints via OpenRouter; code blocks >2 lines stripped from replies; max 1500 chars; rate-limited (5 per 10 min per student) | Unreachable during active exams (403); practice/homework only; never includes solutions; failures degrade gracefully |

**No AI-generated flag or hint can change a grade, reject a submission, or lock out a student without an explicit teacher decision recorded against it.** This is enforced in code: similarity review decisions record a `reviewed_by` and `decision` but never alter `auto_score`; the hint endpoint is exam-blocked and returns hints only.

**Webcam snapshots are cut** — biometric data collected by students, no institutional data-protection agreement, photographs homes and families, contributes almost nothing (a phone under the desk is invisible to a face camera).

---

## 13. API design

All JSON routes live under `/api/`, return `jsonify()`, and never render a template. Page routes return HTML and never return JSON. The two are kept in separate blueprints.

### 13.1 Endpoint groups

| Group | Endpoints | Auth |
|-------|-----------|------|
| Sessions | `POST /api/exams/<id>/start`, `GET /api/sessions/<id>/state`, `POST /api/sessions/<id>/submit`, `POST /api/sessions/<id>/extend` | student |
| Code | `PUT /api/sessions/<id>/questions/<qid>/code` (auto-save), `POST /api/run` (visible tests only), `POST /api/submissions` | student |
| Grading | `GET /api/submissions/<id>`, `POST /api/questions/<id>/regrade`, `GET /api/exams/<id>/grading-progress` | teacher |
| Integrity | `POST /api/sessions/<id>/events`, `GET /api/exams/<id>/monitor` | student/teacher |
| Exams & questions | `POST /api/questions/reorder`, `POST /api/questions/<id>/copy`, `POST /api/exams/<id>/publish`, `POST /api/exams/<id>/duplicate` | teacher |
| Test cases | `POST /api/questions/<id>/tests`, `PATCH /api/tests/<id>`, `DELETE /api/tests/<id>` | teacher |
| Reports | `GET /api/exams/<id>/analytics`, `GET /exams/<id>/export.csv` | teacher |
| System | `GET /api/health`, `GET /api/queue/status` | admin |
| Practice & homework | `POST /api/practice/<qid>/run`, `POST /api/practice/<qid>/attempt`, `POST /api/homework/<id>/attempt`, `POST /api/practice/questions`, `POST /api/practice/questions/<id>/approve` | student/teacher |
| Discussion | `GET /api/classes/<id>/discussion`, `POST /api/classes/<id>/discussion` | class member |
| AI assistant | `POST /api/ai/hint` (practice/homework only — **not** reachable from `/api/exams/` or `/api/sessions/`; exam-blocked: 403 if the student has an active session) | student |
| Similarity | `GET /api/questions/<id>/similarity` (flagged submission pairs for a question) · `POST /api/similarity-pairs/<id>/review` (teacher records `reviewed_by` + `decision`) | teacher |

### 13.2 Structural rule

No route under Practice/homework, Discussion or AI assistant lives near the Sessions/Code/Grading/Integrity groups. That separation is the exam-screen exclusion rule made structural: a routing mistake is visible in a pull request, not a runtime check that might fail silently.

### 13.3 Error format

JSON errors use a consistent shape: `{"error": "<category>", "message": "<human message>", "fields": {...}}`. Plain text is never leaked to the client.

---

## 14. Frontend architecture

### 14.1 Rendering model (hybrid)

| Kind | Pages | Technology | JavaScript |
|------|-------|------------|------------|
| Page routes | 10 of 14 | Jinja2 server-side rendering | None or light |
| Live/update pages | 4 of 14 | Jinja shell + JS | Heavy (exam screen, practice screen) or polling (monitoring) |

**Exam screen** — Monaco editor, countdown, auto-save, Run, Submit, integrity events (tab blur, fullscreen exit, paste attempt, reconnect).
**Practice/homework screen** — Same editor and run panel as the exam screen, **no** countdown, **no** auto-submit, **no** integrity events, **plus** the AI assistant panel. Shares markup and JS macros with the exam screen; the exclusion is visible in the template layer, not just routing.
**Live monitoring** — Jinja shell polling a JSON endpoint every few seconds (WebSockets deferred; polling is trivial and honest).

### 14.2 Template structure

```
templates/
├─ base.html              nav, flash messages, CSS/JS blocks
├─ auth/login.html
├─ app_shell.html          role sidebars, local time, Cobalt design tokens
├─ base.html               nav, flash messages, CSS/JS blocks
├─ auth/login.html
├─ student/
│  ├─ exam_list.html
│  ├─ instructions.html
│  ├─ take.html            the exam screen
│  ├─ exam_result.html     per-student exam result review
│  └─ _ai_hint_panel.html  AI hint panel (practice/homework only)
├─ teacher/
│  ├─ exam_list.html
│  ├─ exam_form.html
│  ├─ question_form.html
│  ├─ preview.html
│  ├─ monitor.html
│  ├─ submission_review.html
│  ├─ results.html
│  ├─ grade_attempt.html   grade one student's whole attempt
│  ├─ similarity.html      similarity flags for an exam/question
│  ├─ similarity_pair.html side-by-side diff of a flagged pair
│  ├─ homework_form.html
│  ├─ practice_moderation.html
│  └─ question_bank.html
├─ admin/
│  ├─ users.html  classes.html  audit.html  dashboard.html
├─ practice/
│  ├─ attempt.html         practice/homework screen (extends exam-screen macros)
│  ├─ author.html          student authors a question
│  ├─ history.html         student attempt history
│  └─ moderate.html        teacher approves/rejects
├─ discussion/
│  └─ board.html
└─ partials/
   ├─ _question_nav.html  _test_case_row.html
   ├─ _result_table.html  _flash.html
   ├─ _ai_assistant_panel.html   ← included by attempt.html only, never by take.html
   ├─ _icons.html         Cobalt icon sprite
   ├─ _test_table.html    per-test results table
   └─ _live_monitor.html  live monitor polling partial
```

Rules: `{% extends "base.html" %}` everywhere; repeated markup into `partials/`; **no business logic in templates**; never build HTML with string concatenation in Python.

### 14.3 Editor specification (Monaco)

**Include:** syntax highlighting, line numbers, auto-indent, tab support, Run button with console panel, Submit button, always-visible timer.

**Exclude (count as help):** autocomplete/IntelliSense, auto-closing brackets/quotes, parameter hints, inline error squiggles (errors appear only on Run), paste from outside, minimap, spellcheck.

```js
monaco.editor.create(container, {
  language: 'python',
  suggestOnTriggerCharacters: false,
  quickSuggestions: false,
  parameterHints: { enabled: false },
  autoClosingBrackets: 'never',
  autoClosingQuotes: 'never',
  wordBasedSuggestions: false,
  autoIndent: 'brackets',
  lineNumbers: 'on',
  minimap: { enabled: false },
});
```

Fallback if Monaco is heavy on lab machines: CodeMirror, then a styled `<textarea>` with Prism.js highlighting.

### 14.4 us21-frontend

A lightweight standalone frontend (`us21-frontend/index.html`, `script.js`, `styles.css`) demonstrating the live-console editor behaviour (Pyodide-based in-browser Python) referenced in `config.py` via `PYODIDE_INDEX_URL`. It is a prototype/spike, not part of the main Flask request path; grading still runs server-side in Judge0.

---

## 15. Learning platform architecture

Runs on the same editor, sandbox and grading pipeline as the exam pillar, but outside timed, invigilated sessions.

| Feature | Implementation |
|---------|---------------|
| Practice mode | `practice_attempts` table (separate from `submissions`); untimed, unlimited runs; same editor/run panel |
| Question bank | `questions` with `source='student'`, `topic`/`difficulty` tags; `practice_sets` bundles; `moderation_status` (pending/approved/rejected) + `rejection_reason` for student-authored questions |
| Homework | `homework_assignments` + `homework_questions` + `homework_snapshots`; soft due date never locks submission |
| Student-authored questions | `questions(source='student')` with `moderation_status='pending'` until a teacher approves; `rejection_reason` stored on reject |
| Discussion board | `discussion_posts` scoped to class or question; `parent_id` for one-level replies; `edited_at` for edit tracking |
| AI assistant | `POST /api/ai/hint` via OpenRouter; Socratic system prompt (one hint + guiding question, never solutions); code blocks >2 lines stripped from replies; max 1500 chars; rate-limited (5 per 10-min window per student); **exam-blocked: 403 if the student has an active session** |
| AI-assisted flags | Similarity detection is advisory evidence for a teacher; review decisions recorded; nothing changes a grade automatically |

Boundary: practice attempts and ai_hints are separate from exam submissions and integrity_events so the learning pillar cannot affect exam data.

---

## 16. Similarity detection (plagiarism stretch, now built)

Local token-based code similarity detection across a question's eligible submissions. It is deterministic, uses only Python's standard library, and is **advisory evidence for a teacher — never a verdict**.

### 16.1 How it works

1. **Opt-in:** `similarity_enabled` is a column on both `exams` and `questions`, defaulting to `0` (off). A teacher explicitly turns it on for an exam or question.
2. **Eligible submissions:** the latest final submission per student, only for sessions with status `submitted` or `expired` — never in-progress work.
3. **Normalisation:** code is tokenised with Python's `tokenize` module (fallback regex for invalid syntax). Identifiers are consistently renamed (`ID1`, `ID2`, …), literals collapsed by type, comments/layout dropped, and starter-code token sequences removed.
4. **Scoring:** shingles (5-token windows) are compared with Jaccard + containment; the score is `max(jaccard, containment)`.
5. **Candidate selection:** pairs above a local floor (0.25), pairs sharing a rare literal/comment, and each student's strongest match — capped at 20 candidates for the teacher's review list.
6. **Flagging:** score ≥ 0.75 is flagged. Flagged pairs are shown side-by-side with shared features (rare literals, shared shingles).
7. **Snapshot hashing:** if the eligible submissions haven't changed since the last analysis, stored rows (including teacher review decisions) are reused. Otherwise all rows for the question are replaced atomically.

### 16.2 Database

- `similarity_pairs` table: one row per canonical pair (`submission_a_id < submission_b_id`), with `local_score`, `shared_features` (JSON), `flagged`, `snapshot_hash`, and review fields (`review_decision`, `reviewed_by`, `reviewed_at`, `review_note`).
- Review decisions: `dismissed` or `follow_up`, recorded with a teacher ID and timestamp. A decision never changes `auto_score` or locks a student out.

### 16.3 Guardrail

Similarity is correlation, not proof. High similarity has innocent causes (short problem, one obvious solution). The system flags pairs for human review only; it never accuses, never notifies a student, and never applies a penalty automatically.

---

## 17. Testing strategy

- **Framework:** pytest (`pytest.ini` sets `testpaths = tests`, `pythonpath = .`)
- **Test database:** `tests/conftest.py` drops and recreates `codeexam_test` from `database/schema.sql` for every test. Tests never point at dev/production; the DB name must end in `_test`.
- **Fixtures:** `app`, `client`, `make_user(role)`, `user_id(PERSON)`, `TEACHER`/`STUDENT`/`ADMIN` constants, `audit_rows`, `outbox`, `login`.
- **Every new endpoint needs:** happy path, unauthorised/wrong-role (403), and validation-failure tests.
- **Unit-test pure logic** without Flask (e.g. `scoring.py`, `similarity.py` tokenisation/scoring); **integration-test the full request path** through the Flask test client.
- **Worker tests** (`test_worker_claim.py`, `test_worker_grading.py`) use `--once` to drain the queue.
- **New test files** cover: AI hints pages and service (`test_ai_hint_pages.py`, `test_ai_hints.py`), similarity comparison/models/routes/service (`test_similarity_*.py`), grading by exam (`test_grading_by_exam.py`), API errors (`test_api_errors.py`), and more.

---

## 18. Infrastructure & operations

### 18.1 Local setup

- Copy `.env.example` to `.env` and fill in secrets (`SECRET_KEY` required).
- `database/local_setup.py` bootstraps the local database and seeds demo data.
- `scripts/check_judge0.py` verifies Judge0 connectivity.

### 18.2 Running

```bash
# Web app
python run.py

# Grading worker (separate process/container)
python -m worker.run

# Tests
pytest

# One-off worker drain
python -m worker.run --once
```

### 18.3 Production deployment

- gunicorn behind Caddy/nginx with TLS (Let's Encrypt)
- `SESSION_COOKIE_SECURE = True` (production only)
- Worker runs as its own container/process
- MySQL and Judge0 in docker-compose; Judge0 not exposed externally
- `APP_ENV=production`

---

## 19. Future enhancements (stretch / out of current scope)

- Weighted test cases
- Per-question analytics (pass rate, average score, time spent)
- WebSockets for live monitoring (polling is the current implementation; add only if polling demonstrably fails under load)
- Hybrid multiple-choice questions
- Multi-language support beyond Python (deferred: each extra language multiplies execution images, limits and edge cases)

---

## 20. Appendix — key design decisions recorded

| Decision | Rationale | Where recorded |
|----------|-----------|----------------|
| MySQL 8, not PostgreSQL | Brief requires MySQL | README §4 |
| Flask + Jinja, not React | Team taught Flask; Jinja needs no JS for most pages; hours go into grading pipeline | README §4 |
| Self-hosted Judge0, not custom sandbox | Security surface exceeds project scope | README §9 |
| MySQL table as queue, not Redis | Fewer services, survives restart, `SKIP LOCKED` | README §7 |
| Server-authoritative clock | Client timers can be paused in dev tools | README §8 |
| Auto-save append-only table | Recover overwritten code; show answer development | README §10 |
| Overrides separate from auto-scores | Audit trail an exam board accepts | README §10 |
| Practice attempts separate from submissions | Learning pillar cannot touch exam data | README §10 |
| No webcam snapshots | Biometric/data-protection risk, minimal value | README §15 |
| No autonomous AI consequences | Teacher decision required for any consequence | README §14/§15 |
| OpenRouter for AI hints (not self-hosted LLM) | Prompting/integration problem, not modelling; no GPU budget | README §14 |
| AI hints stripped of code blocks (>2 lines) | Prevent the assistant from leaking solutions | US-35 / app/services/ai_hint.py |
| AI hints exam-blocked (403 during active session) | Assistant must be unreachable during exams | US-35 / app/controllers/api/ai_hint_api.py |
| AI hint rate limit (5 per 10-min window per student) | Prevent abuse and cost | US-35 / config.py |
| Local token similarity (not external plagiarism service) | Deterministic, standard library only, no data leaves the server | US-33 / app/services/similarity.py |
| Similarity opt-in per exam/question (`similarity_enabled`) | Teacher explicitly turns it on; never on by default | database/patches/2026-12-22_token_similarity.sql |
| Similarity is advisory, never changes a grade | Correlation not proof; teacher review decision required | app/models/similarity_pair.py |
| Exam accommodations set before start | `time_multiplier`/`extra_minutes` copied to session at start | US-09 / app/models/exam_accommodation.py |
| Extra-time column added to `exam_sessions` | Deadline right from the first second | schema.sql / patches |

---

**End of document.** This file is the architectural record; keep it in sync with `README.md`, `AGENTS.md`, and the code as the system evolves.
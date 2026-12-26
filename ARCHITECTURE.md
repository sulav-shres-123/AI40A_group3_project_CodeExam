# CodeExam — Computer Architecture

**Project:** CodeExam — browser-based coding exam & learning platform  
**Team:** Six-person team, Integrated Project (~21 weeks)  
**Date:** 26 December 2026

---

## 1. What CodeExam Does

CodeExam replaces handwritten, on-paper coding exams. Students write real Python code in a stripped-down browser editor, submit it, and the system executes it in an isolated sandbox against hidden test cases, then grades it automatically. Teachers author exams, review results, override scores, and export grades.

Outside of exams, the same platform runs a formative "learning platform": untimed practice mode, teacher-assigned homework, student-authored practice questions, class discussion boards, and an AI assistant that gives hints rather than answers.

---

## 2. High-Level Physical Architecture

Everything runs on a single VPS (2 vCPU, 4 GB RAM, Ubuntu 22.04) via Docker Compose:

```
┌─────────────────────────────────────────────────────────────────────┐
│                         EXTERNAL ACTORS                             │
│  ┌──────────┐  ┌────────────┐  ┌──────────┐  ┌───────────────────┐  │
│  │ Student  │  │   Teacher  │  │   Admin  │  │ Grading Worker    │  │
│  └────┬─────┘  └─────┬──────┘  └────┬─────┘  └─────────┬──────────┘  │
│       │              │              │                   │             │
│       └──────────────┴──────────────┴─────────────────┘             │
│                       HTTPS / HTTP                                   │
└──────────────────────────────┬──────────────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────────────┐
│                 Caddy / nginx  (TLS + reverse proxy)                │
└──────────────────────────────┬──────────────────────────────────────┘
                               │ HTTP
┌──────────────────────────────▼──────────────────────────────────────┐
│                    gunicorn + Flask (web app)                       │
│  Page routes (Jinja HTML)   |   API routes (/api, JSON)             │
└──────────────┬──────────────┴──────────────┬────────────────────────┘
               │                               │
       ┌───────▼───────┐              ┌───────▼───────┐
       │   MySQL 8     │              │   Judge0      │
       │ (20+ tables)  │              │ (sandbox)     │
       │   UTC clocks  │              │ isolated code │
       └───────────────┘              │ execution     │
                                     └───────────────┘
               │
       OpenRouter (AI hints, outbound HTTPS only)
```

### Containers

| Container | Image | Role |
|-----------|-------|------|
| **web** | Python + Flask + gunicorn | Serves pages and JSON API |
| **worker** | Python (`worker/run.py`) | Claims queued submissions, calls Judge0, writes results |
| **mysql** | MySQL 8 | Application database |
| **judge0** | `judge0/judge0` | Isolated code execution sandbox |
| **caddy** / **nginx** | Caddy / nginx | TLS termination, reverse proxy to gunicorn |

Judge0 is **not exposed to the internet** — only the web app and worker call it over the internal Docker network. The database is also bound to the internal network only.

---

## 3. Logical Architecture (Layers)

The code follows a strict one-way flow. A request never reaches the database directly from a route, and a model never handles HTTP.

```
Browser → Routes → Controllers → Services → Models → Database → (Judge0 via worker)
```

| Layer | Location | Responsibility |
|-------|----------|----------------|
| **Routes** | `app/routes/` | Map URLs to controllers. Page blueprints return HTML; API blueprints (`/api/`) return JSON. Kept separate so it is always obvious which is which. |
| **Controllers** | `app/controllers/` | Read form/JSON input, validate, call services, return 200/redirect/400/403/404. Page controllers render HTML; API controllers return JSON. |
| **Services** | `app/services/` | Pure business logic (no Flask request/response where possible). Examples: submissions, sessions, scoring, judge0_client, ai_hint, similarity, clock. |
| **Models** | `app/models/` | One file per table. Raw parameterised SQL (`%s`, never string formatting). Browser-safe `to_dict()` only — never `password_hash`. |
| **Database** | `app/database.py` | One PyMySQL connection per request (`g`). `fetch_one`, `fetch_all`, `execute`, `transaction()`. Forces UTC time zone. |

A shared `BaseController` provides rendering, JSON replies, record lookup (404), ownership checks (403), transactions, and audit logging.

---

## 4. Libraries Used — and Why

| Library | Role | Why it was used |
|---------|------|-----------------|
| **Flask** | Web framework | The team is taught Flask in depth, so a lecturer can debug with them. It provides page routes, JSON routes, blueprints, request/session handling, and a test client for pytest. |
| **Jinja2** | Templating | Ships with Flask. Renders every page on the server. Ten of fourteen pages need no JavaScript at all, saving weeks of frontend work that went into the grading pipeline instead. |
| **PyMySQL** | MySQL driver | Pure Python, installs cleanly in a container. Used with hand-written SQL (no ORM, no Flask-SQLAlchemy, no Flask-Migrate) as required by the project conventions. |
| **Flask-WTF (CSRFProtect)** | CSRF protection | Every POST goes through CSRF protection. Tests disable it via `WTF_CSRF_ENABLED=False`. Token lasts as long as the login session so a student on the exam page for over an hour can still save and submit. |
| **python-dotenv** | Configuration | Reads `.env` in development; real environment variables in production. Keeps secrets out of code. `SECRET_KEY` is required and `create_app()` fails loudly without it. |
| **requests** | HTTP client | The only thing `judge0_client.py` uses. Talks to self-hosted Judge0 over HTTP (batch submit + batch poll) and to OpenRouter for AI hints. |
| **gunicorn** | WSGI server | Runs Flask in production. The Flask dev server is never exposed publicly. |
| **pytest** | Testing | Flask's test client drives routes without a browser. `pytest.ini` sets `testpaths = tests` and `pythonpath = .`. Tests use a fresh `codeexam_test` database every run. |
| **Judge0 (self-hosted)** | Code execution sandbox | Runs untrusted student code in isolated containers with CPU, wall-time, memory, process, and network limits. Chosen over building a custom sandbox because the security surface (fork bombs, infinite loops, memory exhaustion, container escape) exceeds the scope of a six-person student team. |
| **OpenRouter** | AI hint assistant | Hosted LLM API for Socratic hints (practice/homework only). It is a prompting and integration problem, not a modelling problem; no GPU budget to self-host a model. Replies are stripped of code blocks longer than 2 lines so the assistant never leaks solutions. |
| **Monaco editor** | Code editor | VS Code's editor component, deliberately stripped down: syntax highlighting and line numbers kept; autocomplete, auto-closing brackets, parameter hints, inline squiggles, paste-from-outside, minimap, and spellcheck removed so it does not help the student too much during an exam. |
| **Docker / docker-compose** | Containerisation & deployment | Runs web, worker, MySQL, Judge0, and Caddy/nginx on one VPS. Keeps services isolated and reproducible across teammate laptops and production. |
| **Caddy / nginx** | Reverse proxy + TLS | Terminates TLS (Let's Encrypt) and proxies to gunicorn. Judge0 and MySQL are not exposed externally. |

### Deliberately NOT used

| Tool | Reason not used |
|------|-----------------|
| **Flask-SQLAlchemy / Flask-Migrate / Alembic** | The project uses hand-written SQL with PyMySQL, per repo conventions. No ORM drift. |
| **Flask-RESTful / Flask-Marshmallow** | Plain blueprints returning `jsonify()` are enough for ~40 endpoints; less machinery to learn. |
| **Celery / Redis** | The grading queue is a MySQL table (`submissions.status = 'queued'`) using `SELECT ... FOR UPDATE SKIP LOCKED`. One fewer service, survives restarts. |
| **React** | Costs the team 25–40 hours; the brief does not ask for it. Jinja server-renders pages that do not change. |
| **PostgreSQL** | The brief requires MySQL 8. |
| **Webcam snapshots** | Biometric data collected by students, no institutional data-protection agreement, minimal security value (a phone under the desk is invisible to a face camera). |
| **Lockdown browser** | Cannot be done properly from a web page; claiming it would be dishonest. |

---

## 5. Tools Used — and Why

| Tool | Role | Why it was used |
|------|------|-----------------|
| **Git + GitHub** | Version control | Branch protection, pull request review, one issue per task, squash-merge into `develop`, `main` protected. Conventional Commits for history. |
| **pytest** | Test runner | Unit-tests pure logic without Flask; integration-tests the full request path through the Flask test conftest resets `codeexam_test` from `database/schema.sql` for every test. |
| **Docker Compose** | Local dev & production orchestration | Starts web, worker, MySQL, Judge0, and proxy together. Same stack on every teammate's machine and on the VPS. |
| **Caddy / nginx** | Production web server & TLS | Handles HTTPS termination so gunicorn does not need to manage certificates. Let's Encrypt provides free certs. |
| **Let's Encrypt** | TLS certificates | Free, automated certificates via Caddy or nginx. |
| **MySQL 8** | Relational database | Required by the project brief. 20+ tables with foreign keys and CHECK constraints. Times stored in UTC. |
| **Judge0 CE** | Self-hosted execution engine | Open source, purpose-built for running untrusted code safely. Handles process limits, time limits, memory limits, network isolation, and cleanup. |

---

## 6. Two Pillars (Shared Infrastructure, Separate Concerns)

The system is split into two pillars that share the same editor, sandbox, and grading pipeline:

### Exam Platform (Summative, Timed, Locked Down)

- Teacher authors exams with questions, visible sample tests, hidden tests, and point values
- Student takes a timed exam in a stripped-down Monaco editor (no autocomplete, no paste workarounds)
- **Server-authoritative countdown** — the browser displays time, but the server decides when it is up. `started_at` and `deadline_at` are set by the server, never the browser
- Auto-save snapshots so a network drop does not lose work
- Submissions are queued and graded through Judge0 against all hidden tests
- Teacher reviews, overrides scores, exports CSV

### Learning Platform (Formative, Untimed)

- Practice mode: unlimited runs, no timer
- Teacher-assigned homework with soft due dates
- Student-authored questions that wait for teacher approval (`pending` → `approved` / `rejected`)
- Class discussion board (with one-level replies and edit tracking)
- AI hint assistant — hints only, never solutions, and **absent from the exam screen**

The pillars keep data separate so a bug in the learning platform cannot corrupt exam data: `practice_attempts` is separate from `submissions`; `ai_hints` is separate from `integrity_events`.

---

## 7. Key Subsystems

### Grading Pipeline (Flask never executes student code)

1. Student submits code → API writes a `submissions` row with status `queued`, returns immediately
2. Grading worker claims the oldest queued row using `SELECT ... FOR UPDATE SKIP LOCKED` (two workers never grade the same submission)
3. For each hidden test case, the worker POSTs code + stdin to Judge0 with CPU, wall-time, memory, and process limits
4. Judge0 runs it in an isolated container (no network access) and returns stdout/stderr/exit status
5. Worker compares output to expected output, writes one `submission_results` row per test
6. Score = (tests passed ÷ tests total) × question points, rounded to 2 decimals
7. Submission status becomes `graded` — or `error` if infrastructure failed (never silently becomes a zero)

The queue is a MySQL table, not Redis: fewer services, survives restarts.

### Exam State Machine

```
NOT_STARTED → IN_PROGRESS → SUBMITTED → COMPLETE
                      ↑         ↑
              student starts  timer expires / auto-submit
```

Submission flow: `QUEUED → RUNNING → GRADED → REVIEWED` (teacher override possible).

### AI Hint Assistant

- Uses OpenRouter (hosted LLM), not a self-hosted model
- System prompt forces Socratic behavior: one short hint + a guiding question, never the full solution
- Code blocks longer than 2 lines are stripped from replies
- Rate-limited: 5 hints per 10-minute window per student
- **Exam-blocked:** if a student has an active exam session, `/api/ai/hint` returns 403 — enforced in code, not just by hiding the link

### Similarity Detection (Advisory Only)

- Local, token-based comparison of submissions for the same question (Python `tokenize`, standard library only)
- Opt-in per exam and per question (`similarity_enabled`, off by default)
- Flagged pairs (score ≥ 0.75) shown to a teacher for review with shared evidence
- Review decisions (`dismissed` / `follow_up`) recorded but **never change a grade or lock out a student**

---

## 8. Data Model Highlights (~20 tables)

| Table | Purpose |
|-------|---------|
| `users` | Students, teachers, admins (roles) |
| `exams` | Exam definitions (draft / published / closed / archived) |
| `questions` | Exam or practice questions, starter code, points |
| `test_cases` | Visible / hidden tests with expected output |
| `exam_sessions` | A student's timed attempt (server-set start / deadline) |
| `code_snapshots` | Append-only auto-save history |
| `submissions` | Final answers queued for grading |
| `submission_results` | One row per test case per submission |
| `grade_overrides` | Teacher manual scores (never replaces auto_score) |
| `integrity_events` | Tab blur, fullscreen exit, paste attempt, reconnect |
| `ai_hints` | AI hints received in practice / homework |
| `similarity_pairs` | Flagged submission pairs for teacher review |
| `exam_accommodations` | Extra time set before a student starts |
| `discussion_posts` | Class discussion board (replies, edit tracking) |

All times are UTC. Emails are normalised to lowercase. Auto-save and integrity logs are append-only (INSERT only).

---

## 9. Security Architecture

| Threat | Control |
|--------|---------|
| Malicious student code | Judge0 sandbox: no network, CPU / wall / memory / process limits; Flask never executes code |
| Session hijacking | HttpOnly, SameSite=Lax cookies; Secure in production |
| CSRF | Flask-WTF token on every POST |
| Account enumeration | One generic login-failure message |
| Open redirect | `next` parameter must start with `/` |
| XSS | Jinja auto-escapes; no `\|safe` on user content |
| Secrets | `.env` via `python-dotenv`; `SECRET_KEY` required |
| AI autonomy | No AI signal can change a grade without a teacher decision recorded in code |
| Webcam | Cut — biometric data risk, minimal security value |

---

## 10. Frontend Architecture

Hybrid model:
- **10 of 14 pages** are plain Jinja server-rendered HTML with no JavaScript (login, exam lists, authoring forms, results, admin pages)
- **4 pages** need JavaScript: exam screen (Monaco, countdown, auto-save, Run/Submit), practice/homework screen (same editor + AI panel, no timer), live monitoring (polls JSON every few seconds)

The exam screen and practice screen share Monaco configuration and run-panel markup. The practice screen has no countdown, no auto-submit, no integrity-event listeners, and has the AI assistant panel.

---

## 11. Why These Decisions Matter

| Decision | Rationale |
|----------|-----------|
| Flask + Jinja, not React | Team taught Flask; Jinja needs no JavaScript for most pages; saved hours went into the grading pipeline |
| Self-hosted Judge0, not custom sandbox | Security surface exceeds student-team scope; Judge0 is battle-tested |
| MySQL table as queue, not Redis | Fewer services, survives restart, `SKIP LOCKED` prevents double-grading |
| Server-authoritative clock | Client timers can be paused in dev tools; if this breaks, every integrity feature is meaningless |
| Hand-written SQL, no ORM | Repo convention; no ORM drift across six developers |
| AI hints via OpenRouter, not self-hosted | Prompting/integration problem, not modelling; no GPU budget |
| Similarity advisory only | High similarity has innocent causes; system flags pairs for human review, never auto-penalizes |
| No webcam snapshots | Biometric data collected by students, no data-protection agreement, minimal value |

---

**End of document.** This file explains CodeExam's computer architecture, every library used, every tool used, and the reasoning behind each choice.
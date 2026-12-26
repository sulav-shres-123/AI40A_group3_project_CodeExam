# System design

How CodeExam is built, and why it is built that way. The hardware, network and performance side is
in [computer-architecture.md](computer-architecture.md). Every endpoint is listed in [api.md](api.md).

**Contents:** [1 The parts](#1-the-parts) · [2 Layers](#2-the-layers-inside-flask) ·
[3 Submission to grade](#3-from-submit-to-grade) · [4 Database](#4-database) ·
[5 State and time](#5-exam-states-and-server-time) · [6 Decisions](#6-decisions-and-the-alternatives) ·
[7 Patterns](#7-design-patterns-in-the-code) · [8 Security](#8-where-security-is-enforced) ·
[9 Limits](#9-known-limits)

## 1. The parts

CodeExam is five programs. Only Caddy accepts connections from other computers.

```mermaid
flowchart LR
    B["Browser<br/>Jinja pages, Monaco editor,<br/>Pyodide for Run"]
    C["Caddy<br/>HTTPS"]
    W["Flask in Waitress<br/>pages and JSON API"]
    DB[("MySQL 8<br/>data and grading queue")]
    G["Grading worker<br/>python -m worker.run"]
    J["Judge0 sandbox<br/>in its own virtual machine"]

    B -- HTTPS --> C -- "HTTP, this machine only" --> W
    W -- SQL --> DB
    G -- "claim a job, save results" --> DB
    G -- "run code against tests" --> J
    W -. "Run sample tests: visible ones only" .-> J
    W -. "Hints, in practice only" .-> O["OpenRouter<br/>outside AI service"]
```

- **Flask never runs a student's program itself.** Submitting only adds a row to a table. A separate
  worker does the slow, risky part.
- **The website and the worker never talk to each other.** They share only the database, so either can
  be restarted without the other.
- **The AI hint service is optional and outside our system.** Without it only hints stop working. It never
  receives a hidden test, a name or an email.
- **Both start from the same `create_app()`**, so they always use the same settings and models.

## 2. The layers inside Flask

We followed the module's MVC structure and added `services/` for rules that more than one page needs.

```mermaid
flowchart TD
    R["routes/<br/>which URL, which roles"] --> C["controllers/<br/>read the request, choose the reply"]
    C --> S["services/<br/>exam rules: deadlines, scoring, similarity"]
    C --> M["models/<br/>one class per table, its SQL"]
    S --> M
    M --> D["database.py<br/>connection and transactions"]
    C --> T["templates/<br/>HTML for pages"]
    K["worker/<br/>queue, grading"] --> S
    K --> M
```

| Layer | Job | Must not |
|---|---|---|
| `routes/` | Connect a URL to a controller method and state its roles | Contain logic |
| `controllers/` | Check input and ownership, call a service or model, answer with a page or JSON | Decide exam rules |
| `services/` | Rules used in several places, such as `compute_deadline()` and `partial_score()` | Know about HTML or HTTP status pages |
| `models/` | Read and write one table. Queries that join several tables may be in a service | Know who is asking |
| `worker/` | Claim, grade and score queued work | Be imported by a controller |

The benefit shows in the deadline rule. `compute_deadline()` is a plain function used when a student
starts, when a teacher gives extra time and in the tests, so there is only one version of the rule.

## 3. From submit to grade

```mermaid
sequenceDiagram
    actor S as Student
    participant F as Flask
    participant DB as MySQL
    participant W as Worker
    participant J as Judge0

    S->>F: POST /api/sessions/12/submit
    F->>F: own session? still active? before the deadline?
    F->>DB: one transaction: save answers as "queued", end the session
    F-->>S: 200 submitted
    Note over S,F: The student is finished. Grading happens later.

    loop until the queue is empty
        W->>DB: is anything queued?
        W->>J: are you up?
        W->>DB: SELECT ... FOR UPDATE SKIP LOCKED, then mark "running"
        W->>J: run the code once per test, no network, with limits
        J-->>W: output, time, memory
        W->>DB: one transaction: one result per test, the score, "graded"
    end
```

What happens when something fails:

| Failure | Result |
|---|---|
| The browser closes before submitting | Code is auto-saved every 5 seconds. At the deadline the server submits the last save |
| The worker is off | Submissions wait in the queue. Students can still take and submit exams |
| The worker stops while grading | A job left "running" for 10 minutes goes back in the queue |
| Judge0 is off | The worker claims nothing, so submissions stay queued and use up no attempts |
| Judge0 answers but fails | The job goes back in the queue and the worker pauses. After 5 tries it is marked `error` for a teacher, **with no score, never 0** |
| Two workers want the same job | `SKIP LOCKED` makes the second one take the next job |

## 4. Database

There are 24 tables, all defined in [`database/schema.sql`](../database/schema.sql). What each one is for
is in [database.md](database.md).

**Exams and grading**

```mermaid
erDiagram
    users ||--o{ classes : teaches
    users ||--o{ class_students : "is in"
    classes ||--o{ class_students : has
    users ||--o{ exams : writes
    exams ||--o{ exam_classes : "assigned to"
    classes ||--o{ exam_classes : takes
    exams ||--o{ questions : contains
    questions ||--o{ test_cases : "checked by"
    exams ||--o{ exam_sessions : "sat in"
    users ||--o{ exam_sessions : sits
    exams ||--o{ exam_accommodations : "extra time"
    exam_sessions ||--o{ code_snapshots : "auto-saves"
    exam_sessions ||--o{ integrity_events : logs
    exam_sessions ||--o{ submissions : produces
    questions ||--o{ submissions : answers
    submissions ||--o{ submission_results : "one per test"
    submissions ||--o| grade_overrides : "manual mark"
    submissions ||--o{ similarity_pairs : "compared in"

    exam_sessions {
        int id PK
        int exam_id FK "unique with student_id"
        int student_id FK
        datetime started_at "set by the server"
        datetime deadline_at "set by the server"
        varchar status "active, submitted, expired"
    }
    submissions {
        int id PK
        int session_id FK
        int question_id FK
        varchar status "queued, running, graded, error"
        decimal auto_score "NULL until graded"
        int attempts
        datetime claimed_at
    }
    test_cases {
        int id PK
        int question_id FK
        text expected_stdout
        bool is_hidden "never sent to students"
    }
```

**Learning side and audit**

```mermaid
erDiagram
    users ||--o{ homework_assignments : sets
    classes ||--o{ homework_assignments : receives
    homework_assignments ||--o{ homework_questions : includes
    homework_assignments ||--o{ homework_snapshots : "saved drafts"
    questions ||--o{ homework_questions : "used in"
    users ||--o{ practice_sets : creates
    practice_sets ||--o{ practice_set_questions : includes
    questions ||--o{ practice_set_questions : "used in"
    users ||--o{ practice_attempts : makes
    questions ||--o{ practice_attempts : "tried in"
    homework_assignments |o--o{ practice_attempts : "attempt for"
    users ||--o{ ai_hints : receives
    homework_assignments |o--o{ ai_hints : "asked in"
    classes ||--o{ discussion_posts : discusses
    users ||--o{ discussion_posts : writes
    discussion_posts |o--o{ discussion_posts : replies
    users |o--o{ audit_log : "acted in"
```

### Rules the database enforces itself

Application code can have a bug or lose a race, so the most important rules are constraints too.

| Rule | How |
|---|---|
| One session per student per exam | `UNIQUE (exam_id, student_id)` |
| An exam that students have started can't be deleted | `exam_sessions.exam_id` is `ON DELETE RESTRICT` |
| One result per test, even after a regrade | `UNIQUE (submission_id, position)` |
| A manual mark never replaces the automatic one | A separate `grade_overrides` table |
| Only valid statuses | `CHECK` constraints |
| History survives when an account is removed | `audit_log.actor_id` is `ON DELETE SET NULL` |

### Normalisation

The tables are in third normal form, apart from three values we copy on purpose:

- `submission_results.is_hidden` is copied from the test, so an old result still shows what the student
  was allowed to see at that time.
- `submissions.tests_passed` and `tests_total` could be counted from the results, but the results page
  shows them for a whole class at once.
- `exam_sessions.deadline_at` could be calculated, but storing it makes the deadline a fact that every
  part of the system reads in the same way.

### Indexes

Each index was added for one specific query:

| Index | Query |
|---|---|
| `submissions (status, id)` | Worker: the oldest queued job |
| `exam_sessions (status, deadline_at)` | Worker: active sessions past their deadline, checked every 2 seconds |
| `submissions (session_id, question_id, id)` | The latest answer to a question |
| `code_snapshots (session_id, question_id, id)` | The latest auto-save |
| `discussion_posts (class_id, created_at, id)` | One page of a class board, newest first |

The measured effect of the deadline index is in [results](results/README.md#3-the-deadline-index).

## 5. Exam states and server time

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> published : has a hidden test and a class
    published --> draft : only before any student starts
    draft --> archived
    published --> archived
    closed --> archived
    archived --> draft : never started
    archived --> published : started, window still open
    archived --> closed : started, window over
```

A published exam also opens and closes by its times (`opens_at`, `closes_at`). That is worked out from
the clock on each request, so no scheduled job is needed to open an exam.

After the first student starts, questions, tests and assigned classes are locked, because everyone
must be graded on the same tests.

**The server decides the time.** The deadline is set once, when the student starts:

```
deadline = min(start + duration × multiplier + extra minutes, exam close time)
```

The countdown in the browser is only a display. Every save, run and submit goes through
`require_active_session()`, which compares the stored deadline with the server's clock. Changing the
laptop's clock has no effect.

## 6. Decisions and the alternatives

| We chose | Instead of | Because | What it costs us |
|---|---|---|---|
| **PyMySQL and our own SQL** | SQLAlchemy | The module teaches it, every query can be read and explained, and the queue needs `FOR UPDATE SKIP LOCKED` | We write more code and must remember `%s` placeholders and transactions, so `BaseModel` does both |
| **Our own small connection pool** (`app/connection_pool.py`) | SQLAlchemy's pool, or a new connection for every request | The module allows only PyMySQL, and opening a connection was the slowest part of every page. The pool made pages [more than twice as fast](results/README.md#4-the-connection-pool) | About 70 lines we must test ourselves, for example when MySQL restarts |
| **MySQL 8** | PostgreSQL, as in our proposal | The module requires it, and version 8 has `SKIP LOCKED`, the one feature we wanted PostgreSQL for | Its default isolation level caused a deadlock, which we [found and fixed](results/README.md#1-the-deadlock-the-load-test-found) |
| **A queue in MySQL** | Redis with Celery | Saving the answer and queueing it are one transaction, so an answer can't be saved but forgotten. There is one less server to run | The worker checks every 2 seconds, so grading can start up to 2 seconds late |
| **Judge0** | Our own Docker sandbox | Running untrusted code safely is a specialist job, and a mistake would expose the server | It needs a Linux virtual machine with cgroup v1 |
| **Pyodide for Run, Judge0 for grading** | Judge0 for everything | Judge0 can't pause for `input()`. Running in the browser feels like a real terminal and costs the server nothing | Two Python versions, 3.12 in the browser and 3.8 in Judge0. The Judge0 result is the one that counts |
| **Polling every few seconds** | WebSockets, as in NFR-04 | A teacher's monitor that is 5 seconds old is still useful. Polling uses ordinary requests and recovers by itself after a network drop | More requests, and updates are a few seconds late |
| **Jinja pages with JavaScript where needed** | React | Every member can work on every page and there is no build step. Only the exam screen is a rich application | The exam screen's JavaScript file is large |
| **Admins own accounts and class lists** | Teachers sign up by themselves | Class lists decide who sees an exam, so only one audited role should change them | Teachers must ask an admin |
| **Lock questions after the first start** | Keep versions of each question | It is simple to explain and test | A mistake found during an exam can only be corrected in its wording |

**Changes from the proposal:** PostgreSQL became MySQL and WebSockets became polling. In both cases the
requirement behind the choice is still met: safe concurrent grading, and a live view for teachers.

## 7. Design patterns in the code

| Pattern | Where | What it gives us |
|---|---|---|
| Application factory | `create_app()` in `app/__init__.py` | The site, the worker and each test build the app with their own settings |
| Template method | `BaseModel.from_row()` calls `_build()` | A model describes its columns and inherits reading, saving and deleting |
| Abstract base class | `BaseModel`, `BaseRoutes` | Python refuses to create a child that forgot `to_dict()` or `register()` |
| Polymorphism | `BaseController.find_owned(model, ...)` | One method does the 404 and 403 checks for every kind of record |
| Decorator | `role_required("teacher", "admin")` | Access rules are visible next to the URL |
| Encapsulation | `Database.__connection` is private | Nobody can skip the transaction rules |
| Object pool | `ConnectionPool` | Slow-to-open database connections are reused |
| Producer and consumer | `submissions` table and `worker/` | A burst of submissions waits instead of overloading the site |

**Nested transactions.** `with db.transaction():` inside another one joins it, and only the outermost
block commits. A change and its audit row are therefore saved together or not at all, even though they
are written by different models.

## 8. Where security is enforced

| Question | Checked in |
|---|---|
| Who is logged in, and is the account active? | `load_current_user()`, before every request |
| Does this role have access? | `role_required()` on the route |
| Does this record belong to them? | `find_owned()` and `require_active_session()` |
| Did the request come from our own page? | CSRF token on every POST |
| Could this text run as code in a page? | Jinja escaping, then the Content-Security-Policy |
| Could this text run as SQL? | `%s` placeholders in every query |

Hidden tests are left out when the server builds the reply. They are never sent and then hidden by the
page. The threats we considered are in
[computer-architecture.md](computer-architecture.md#7-threats-and-defences).

## 9. Known limits

- **Two files are too large:** `exam_workspace.js` (about 3,000 lines) and `teacher_controller.py` (about
  900). Each grew one story at a time. We chose not to split them just before the deadline, because
  the exam screen is the riskiest part to break.
- **Python is the only language switched on**, as our proposal set for the first version. Judge0 already has
  others installed and each exam stores its language, but the worker always sends Python. Adding one
  needs a language choice for teachers, the matching Judge0 id in the worker, editor support, and
  **Run** through Judge0, because the browser console is Python only.
- **Run sample tests holds a web thread** while Judge0 runs the visible samples. With 8 threads, 8 students
  doing it together would make others wait. **Run** uses the browser and has no such limit, and each
  student is limited to 10 runs a minute. Moving sample runs to the queue would remove this limit.
- **The rate limiter lives in memory**, so it is correct for one web process only. With several, it
  would have to move to the database or Redis.
- **The full-screen, paste and tab-switch checks can be bypassed**, for example with a phone. They are
  signals for a teacher to look at and never change a grade.

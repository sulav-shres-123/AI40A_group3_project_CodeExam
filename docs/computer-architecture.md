# Computer architecture

What the hardware, operating system and network do when CodeExam runs, how we measured it, and what
those measurements changed. The software design is in [architecture.md](architecture.md).

**Contents:** [1 The machine](#1-the-machine) · [2 One request](#2-one-request-from-click-to-page) ·
[3 Processes and threads](#3-processes-threads-and-what-each-waits-for) · [4 Memory](#4-memory-and-storage) ·
[5 Concurrency](#5-concurrency) · [6 Performance](#6-performance) ·
[7 Threats](#7-threats-and-defences) · [8 Scaling](#8-how-it-would-scale)

## 1. The machine

Everything runs on one laptop: Intel Core Ultra 7 258V (8 cores), 32 GB of memory, Windows 11.
Judge0 runs in a Linux virtual machine on the same laptop, with **1 virtual CPU and 4 GB of memory**.

```mermaid
flowchart TB
    subgraph HW["Laptop: 8 cores, 32 GB"]
        subgraph OS["Windows 11"]
            C["Caddy<br/>ports 80 and 443"]
            W["Waitress: 1 process, 8 threads<br/>127.0.0.1:8000"]
            K["Worker: 1 process, 1 thread"]
            M[("MySQL<br/>127.0.0.1:3306")]
            subgraph VM["Linux virtual machine: 1 CPU, 4 GB"]
                J["Judge0<br/>127.0.0.1:2358"]
                X["A new isolated box<br/>for every test"]
            end
        end
    end
    C --> W --> M
    K --> M
    K --> J --> X
```

**Why a virtual machine?** Judge0 limits programs with a Linux kernel feature called control groups,
version 1. Windows doesn't have it, and Docker Desktop provides only version 2. The virtual machine
also adds a second wall: code that escaped the sandbox would still be inside a separate computer.

## 2. One request, from click to page

```mermaid
sequenceDiagram
    participant B as Browser
    participant D as DuckDNS
    participant C as Caddy
    participant W as Waitress thread
    participant F as Flask
    participant M as MySQL

    B->>D: which address is codeexam.duckdns.org?
    D-->>B: the laptop's Wi-Fi address
    B->>C: TCP connection, then TLS 1.3 handshake
    B->>C: GET /student/exams with the session cookie
    C->>W: the same request over HTTP, inside this machine
    W->>F: a free thread calls the app
    F->>F: check the cookie's signature, read the user id
    F->>M: load the user, then the exams
    M-->>F: rows
    F-->>B: HTML and security headers
    Note over W: The thread is free for someone else
```

**HTTP is stateless: the server doesn't remember the last request.** The browser sends a cookie each
time, holding the user's id and a signature made with `SECRET_KEY`. A student can read the cookie but
can't change it, because the signature would no longer match. The role is not taken from the cookie: it
is loaded from the database on every request, so a deactivated account loses access at once.

Because nothing important is kept in the web process, restarting it signs nobody out and loses no
saved work.

## 3. Processes, threads, and what each waits for

| Part | Runs as | Spends its time | So we |
|---|---|---|---|
| Website | 1 process, 8 threads | Waiting for MySQL (input/output) | Use threads: while one waits, another works |
| Worker | 1 process, 1 thread | Waiting for Judge0 | Keep it separate, so a slow grade never slows a page |
| Judge0 | Virtual machine, 1 CPU | Calculating | Treat it as the scarce resource and queue the work |
| Run code | The student's own browser | Calculating | Use the student's CPU instead of ours |

Python lets only one thread run Python code at a time (the global interpreter lock). That is acceptable
for the website, which mostly waits, and it is why student programs are kept out of it.

**Run code uses the student's computer.** Pyodide is Python compiled to WebAssembly. It runs in a web
worker, a separate thread, so an endless loop can't freeze the page. For `input()`, that thread sleeps on
shared memory (`SharedArrayBuffer`) until the student presses Enter. Browsers allow shared memory only on
isolated pages, because of the Spectre processor flaw, so the exam page sends two extra headers
(`app/services/isolation.py`).

## 4. Memory and storage

| Where | What | If the power fails |
|---|---|---|
| Browser memory | Code typed in the last 5 seconds | Lost |
| Web process memory | Rate-limit counters only | Lost, and it doesn't matter |
| MySQL memory | Recently used rows and indexes | Rebuilt from disk |
| MySQL on disk | Everything else, including the queue | Kept: InnoDB writes its log to disk before confirming a commit |

A student is told "submitted" only **after** the commit, so that message is a promise the disk can keep.

**Limits on memory and time.** Each test gets 128 MB, 2 seconds of CPU, 5 seconds in total and 30
processes, and we keep at most 64 KB of its output. CPU time and total time are both needed: an endless
loop uses CPU, but `sleep(1000)` uses almost none, so only the total time stops it.

**Database connections are reused.** Opening one takes a network handshake and a password check, about
22 ms, while a query that uses an index takes about 0.2 ms. `app/connection_pool.py` keeps up to 8 open, one for
each web thread. A request borrows one and gives it back. Three rules keep this safe:

1. Only one request can hold a connection at a time.
2. It is rolled back before it goes back, so nobody sees another request's unsaved changes.
3. It is checked before it is reused, so a MySQL restart doesn't break the next page.

The cost is up to 8 idle connections held open in MySQL, which allows 151 by default.

## 5. Concurrency

Four cases where two things happen at once, and what makes each one safe:

| Case | Danger | Protection |
|---|---|---|
| Two workers look for work | The same answer is graded twice | `SELECT ... FOR UPDATE SKIP LOCKED` |
| A student presses Start in two tabs | Two sessions, or extra time | `UNIQUE (exam_id, student_id)`. The second tab gets the first session |
| The deadline passes while a student submits | The answer is submitted twice | Both lock the session row first. The second one finds it closed and stops |
| A whole class submits together | Database deadlock | `READ COMMITTED` isolation |

The last one was a **real fault that our load test found**. By default, MySQL locks the gaps between rows
as well as the rows. Submitting first runs an `UPDATE` to un-mark an older answer. For a first submission
there is none, so MySQL locked the empty gap where it would be:

```mermaid
sequenceDiagram
    participant A as Student A
    participant M as MySQL
    participant B as Student B
    A->>M: UPDATE old answer (none): locks the gap
    B->>M: UPDATE old answer (none): locks the same gap
    A->>M: INSERT new answer
    Note over A,M: waits for B's gap
    B->>M: INSERT new answer
    Note over M,B: waits for A's gap
    M--xB: Deadlock. B is cancelled and sees an error
```

With 30 students, **32 of 150 submissions failed**. We changed the isolation level to `READ COMMITTED`,
which doesn't lock those gaps, and **0 of 150 failed**. `tests/test_simultaneous_submit.py` keeps the
fault from coming back.

## 6. Performance

Full numbers and how to repeat them: [results](results/README.md).

| Measured | Result | What it told us |
|---|---|---|
| Main pages, without and with the connection pool | 35 to 41 ms, then 13 to 19 ms | Opening connections was more than half the time of every page |
| Memory of the web server | about 65 MB, with or without the pool | Memory isn't a limit on this laptop |
| 30 students submit together | All accepted within 0.7 s, and within 0.3 s with the pool | The queue separates a fast reply from slow grading |
| Whole class graded | 2 to 3 minutes | Acceptable for an exam, too slow for instant feedback |
| 1 worker or 2 | 146 s or 139 s on average | Workers are not the bottleneck |
| One test in Judge0 | 0.87 s, of which the program is 0.03 s | The cost is creating the sandbox |
| Deadline query, 20,000 sessions | 34.4 ms without an index, 0.21 ms with it | The index matters more as exams build up |

**Adding workers didn't help because they all wait for the same Judge0.** Speeding up a part that isn't
the bottleneck changes almost nothing, which is the idea behind Amdahl's law. The database index is the
opposite case: a small change in the right place made one query about 160 times faster.

## 7. Threats and defences

| Threat | Defence | Where | Proved by |
|---|---|---|---|
| Student code attacks the server | Judge0 in a virtual machine: no network, limits on CPU, memory, processes and files | `services/sandbox.py`, `judge0/` | [test_sandbox_judge0.py](../tests/test_sandbox_judge0.py) |
| Student code runs for ever, or starts endless processes | 2 s of CPU, 5 s in total, 30 processes | `config.py` | [test_sandbox_judge0.py](../tests/test_sandbox_judge0.py) |
| A student asks the API for hidden tests | The server never puts them in a student's reply, only how many there are | `models/test_case.py` | [test_hidden_tests.py](../tests/test_hidden_tests.py) |
| A student changes the clock or calls the API directly | The deadline is in the database and every call is checked against the server's clock | `services/sessions.py` | [test_session_questions.py](../tests/test_session_questions.py) |
| Someone on the Wi-Fi reads the traffic | HTTPS with TLS 1.3, and the cookie is sent only over HTTPS | `deploy/Caddyfile`, `config.py` | Checked by hand |
| Password guessing | 5 failures per account and address, and 50 per address, in 5 minutes | `services/rate_limit.py` | [test_security.py](../tests/test_security.py) |
| Stolen database | Passwords are stored as salted hashes | `models/user.py` | [test_auth.py](../tests/test_auth.py) |
| A script hidden in a question or answer | Jinja escapes it, and the Content-Security-Policy blocks scripts that aren't ours | `services/security_headers.py` | [test_security.py](../tests/test_security.py) |
| Another site submits a form as the user | CSRF token, and a `SameSite=Lax` cookie | `app/__init__.py` | [test_long_exam_session.py](../tests/test_long_exam_session.py) |
| A name like `=HYPERLINK(...)` in an exported CSV | Cells that look like formulas are saved as text | `teacher_controller.py` | [test_security.py](../tests/test_security.py) |
| Someone connects straight to MySQL or Judge0 | Both listen on `127.0.0.1` only | `my.ini`, `judge0/docker-compose.yml` | Checked by hand |

**An example of that last row.** While preparing the deployment we found that MySQL was listening on every
network address and an old firewall rule allowed anyone to connect. Only the password protected it. We set
`bind-address` to this computer only, so there is now nothing on the network to connect to.

**What we don't claim.** A student with a second device can still cheat, and the laptop is a single point
of failure: if it sleeps or loses power, the site stops. Submitted and auto-saved work is kept.

## 8. How it would scale

| If this became the problem | The next step |
|---|---|
| Grading is slow | More virtual CPUs or a second Judge0, then more workers. The queue already supports several |
| Pages are slow | More Waitress processes on more machines, with the rate limiter moved to shared storage |
| One laptop isn't reliable enough | A server, with a copy of the database on a second one |

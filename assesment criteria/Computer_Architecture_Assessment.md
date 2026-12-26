# CodeExam — Computer Architecture Audit & Analysis

> **Scope:** Evaluation of the implemented CodeExam codebase (`AI40A_group3_project_CodeExam/`) against the **Computer Architecture (Weight: 10%)** rubric: memory/resource management, client-server communication, concurrency/scalability, concrete security practices, performance/memory profiling, and threat modeling.

---

## 1. Implementation Status Summary (What Is Implemented vs. Missing)

| Rubric Criterion | Status | Evidence in Codebase | What Is Missing / Gap |
| :--- | :--- | :--- | :--- |
| **Flask request lifecycle & DB resource management** | **Implemented** | `app/__init__.py` (`teardown_appcontext(close_db)`), `app/database.py` (`get_db()`, `close_db()`, `Database.transaction()`), `worker/run.py` (`with app.app_context():`) | — |
| **Connection pooling** | **Missing** | `app/database.py` calls `pymysql.connect(...)` on every request via `get_db()` and closes it on teardown | No connection pool (e.g., `DBUtils.PooledDB` or SQLAlchemy pool); every HTTP request & worker tick pays TCP + MySQL auth overhead |
| **Caching** | **Missing** | No `Flask-Caching`, `Redis`, or `functools.lru_cache` in `app/` or `requirements.txt` | `User.find_by_id()` runs a DB query on every request in `load_current_user()`; exam/question metadata is not cached |
| **Upload & sandbox resource limits** | **Implemented** | `config.py` (`MAX_CONTENT_LENGTH = 32 MB`, `ROSTER_MAX_BYTES = 1 MB`, `MAX_PROFILE_PHOTO_BYTES = 1 MB`, `JUDGE0_CPU_TIME_LIMIT = 2s`, `JUDGE0_WALL_TIME_LIMIT = 5s`, `JUDGE0_MEMORY_LIMIT_KB = 128000`, `JUDGE0_MAX_PROCESSES = 30`), `app/services/profile_photo.py` | — |
| **Client-server communication (HTTP cycle, statelessness)** | **Implemented** | `app/routes/` (HTML) vs `app/routes/api/` (JSON), `app/controllers/base_controller.py`, `app/auth.py`, `app/services/isolation.py` (`COOP`/`COEP`), `app/services/judge0_client.py` (`requests.Session()`) | — |
| **Input sanitisation & validation** | **Implemented** | `app/controllers/api/helpers.py` (`parse_number`, `parse_datetime`), `app/controllers/base_controller.py` (`json_body`, `find_owned`), `app/controllers/auth_controller.py` (`next_url` open-redirect check), `app/services/profile_photo.py` (Pillow re-encoding, `DecompressionBombError`), Jinja2/MarkupSafe auto-escaping | — |
| **Parameterised queries (SQL injection)** | **Implemented** | `app/database.py`, `app/models/base_model.py` (`_check_columns`, `_where`, `%s` placeholders), all models & worker queries | — |
| **Session management & CSRF** | **Implemented** | `config.py` (`SESSION_COOKIE_HTTPONLY = True`, `SESSION_COOKIE_SAMESITE = "Lax"`, `SESSION_COOKIE_SECURE = APP_ENV == "production"`, `WTF_CSRF_ENABLED = True`), `app/controllers/auth_controller.py` (`session.clear()` on login, POST-only logout) | — |
| **Salted password hashing** | **Implemented** | `app/models/user.py` (`werkzeug.security.generate_password_hash`, `check_password_hash`, `secrets.token_urlsafe(9)` for temporary passwords) | — |
| **Rate limiting** | **Partially Implemented** | `app/services/rate_limit.py` (`RateLimiter` with `threading.Lock` + `deque` on `/api/run`: 10/min), `app/controllers/api/ai_hint_api.py` (DB-backed 5 hints / 10 min) | **No rate limiting on `/login`** (brute-force risk); in-memory `RateLimiter` does not share state across multiple WSGI worker processes |
| **HTTPS / TLS & Production WSGI** | **Partially Implemented** | `config.py` sets `SESSION_COOKIE_SECURE = APP_ENV == "production"`; `all/CodeExam_Architecture_Guide.md` plans Caddy | No `Caddyfile`, Nginx config, `Strict-Transport-Security` (HSTS) header, or Gunicorn/Waitress config in the repo; `run.py` uses Flask dev server |
| **Concurrency & scalability** | **Partially Implemented** | `worker/queue.py` (`SELECT ... FOR UPDATE SKIP LOCKED`, `reclaim_stale()`), `worker/run.py` (decoupled async grading worker), `RateLimiter` (`threading.Lock`) | No multi-worker WSGI deployment config, no load-testing or horizontal scaling benchmarks |
| **Performance / memory profiling results** | **Missing** | Only `judge0/linux_test_report.txt` exists (10 Judge0 functional tests passing in 14.85s) | No `cProfile`, `tracemalloc`, memory footprint, or concurrent request latency profiling results in the repository |
| **Threat model / risk assessment** | **Missing (as a doc)** | Security controls are implemented in code across `auth.py`, `base_model.py`, `judge0.conf.example`, etc. | No dedicated threat model / risk assessment document mapping threats to implemented mitigations and residual risks |

---

## 2. Memory & Resource Management

### 2.1 Flask Request Lifecycle & Database Connections (Implemented)
CodeExam manages database connections per HTTP request using Flask's application context (`g`) and teardown hooks:
1. On the first DB access in a request, `get_db()` in `app/database.py` instantiates `Database()`, opening a `PyMySQL` connection (`DictCursor`, `autocommit=False`, `charset="utf8mb4"`, UTC timezone).
2. `Database.transaction()` tracks nesting depth (`self.__depth`) so nested writes (e.g., updating a record and writing an `AuditLog` entry) commit atomically on the outermost block or roll back on exception.
3. `app/__init__.py` registers `app.teardown_appcontext(close_db)`, which calls `self.__connection.rollback()` and `self.__connection.close()` at the end of every request—preventing connection leaks even when exceptions occur.
4. Similarly, the background grading process (`worker/run.py`) wraps each `tick()` in `with app.app_context():` so connections are closed after every poll cycle rather than staying open indefinitely.

### 2.2 Bounded Payloads, Uploads & Sandbox Resources (Implemented)
- **HTTP Request & Upload Limits (`config.py`, `app/services/profile_photo.py`):**
  - `MAX_CONTENT_LENGTH = 32 * 1024 * 1024` (32 MB) prevents memory exhaustion from oversized HTTP bodies, returning a JSON `413` error (`app/__init__.py`).
  - `ROSTER_MAX_BYTES = 1 MB` caps CSV roster imports.
  - Uploaded profile photos are decoded via Pillow (`Image.open`), guarded against `Image.DecompressionBombError`, EXIF-transposed, resized to `1024x1024`, and iteratively compressed to JPEG under `MAX_PROFILE_PHOTO_BYTES = 1 MB`.
  - AI hint inputs are bounded in `app/controllers/api/ai_hint_api.py` (`MAX_CODE = 20000`, `MAX_RUN_OUTPUT = 4000`, `MAX_MESSAGE = 500`).
- **Judge0 Sandbox Limits (`config.py`, `judge0/judge0.conf.example`):**
  - Untrusted student code never executes inside the Flask process. It is dispatched to Judge0 with strict cgroup/resource caps per test case: `JUDGE0_CPU_TIME_LIMIT = 2` s, `JUDGE0_WALL_TIME_LIMIT = 5` s, `JUDGE0_MEMORY_LIMIT_KB = 128000` (~128 MB), `JUDGE0_MAX_PROCESSES = 30` (fork-bomb mitigation), and `JUDGE0_MAX_FILE_SIZE_KB = 1024`.
- **Browser-Side Execution (`PYODIDE_INDEX_URL`, `app/services/isolation.py`):**
  - Interactive `"Run code"` with `input()` runs in the student's browser via Pyodide (WebAssembly + Web Worker) rather than consuming server CPU/RAM.

### 2.3 Missing Resource-Management Optimizations
1. **No Connection Pooling:** `get_db()` opens a brand-new TCP connection and MySQL session on every request. Under concurrent exam load (e.g., auto-save + status polling), connection setup/teardown becomes a bottleneck.
   - *Recommendation:* Introduce `DBUtils.PooledDB` (wrapping `pymysql`) in `app/database.py` so connections are reused across requests while preserving `teardown_appcontext` return-to-pool semantics.
2. **No Application Caching:** `load_current_user()` queries `users` on every single request, and read-heavy endpoints (exam instructions, question lists) hit MySQL repeatedly.
   - *Recommendation:* Add `Flask-Caching` (or a TTL cache / Redis) for immutable/rarely changing exam metadata and short-TTL user lookups (invalidated on deactivation/password change).

---

## 3. Client-Server Communication & Statelessness

- **Stateless HTTP + Signed Cookie Sessions:** HTTP is stateless; authentication state is carried in a signed Flask session cookie (`itsdangerous`) containing only `user_id`. On every request, `app/auth.py` (`load_current_user`) re-queries the database to verify the user exists and `user.active` is still `True`—meaning deactivated accounts are locked out immediately despite stateless HTTP.
- **Dual Route Architecture:**
  - **HTML Page Routes (`app/routes/*.py`):** Return server-rendered Jinja2 templates (`render_template`).
  - **JSON API Routes (`app/routes/api/*.py`):** Return structured JSON (`jsonify`) with semantic HTTP status codes (`200`, `201`, `204`, `400`, `401`, `403`, `404`, `409`, `413`, `429`, `502`, `503`) for SPA-like exam editing, auto-save, and live status polling.
- **Cross-Origin Isolation (`app/services/isolation.py`):** Sends `Cross-Origin-Opener-Policy: same-origin` and `Cross-Origin-Embedder-Policy: require-corp` on the exam workspace and `js/python_worker.js` so the browser enables `SharedArrayBuffer` for blocking `input()` in Pyodide.
- **Outbound HTTP Resilience (`app/services/judge0_client.py`):** Reuses a `requests.Session()` (HTTP keep-alive) to Judge0, base64-encodes `source_code`, `stdin`, and outputs to prevent binary/encoding corruption in JSON, and enforces `JUDGE0_HTTP_TIMEOUT = 10` s.

---

## 4. Scalability & Concurrency Considerations

### What Is Implemented
- **Decoupled Asynchronous Grading Queue (`worker/run.py`, `worker/queue.py`):**
  - Submitting an exam writes a `submissions` row (`status = 'queued'`) and returns immediately, keeping Flask request latency low.
  - Separate worker processes poll MySQL (`WORKER_POLL_SECONDS = 2`) and claim jobs using `SELECT id FROM submissions WHERE status = 'queued' ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED`. This row-level lock + `SKIP LOCKED` allows **multiple worker instances** to run concurrently without double-grading or lock contention.
  - `reclaim_stale(older_than_minutes=10)` rescues jobs abandoned by crashed workers, and `WORKER_MAX_ATTEMPTS = 5` prevents poison-pill infinite retries.
- **Thread-Safe In-Memory Rate Limiting (`app/services/rate_limit.py`):**
  - `RateLimiter` uses `threading.Lock()` around a `collections.deque` of monotonic timestamps per user.

### What Is Missing
1. **Production WSGI Server:** `run.py` uses Flask's built-in development server (`app.run()`), which is not designed for concurrent production traffic. A production WSGI server (e.g., `gunicorn -w 4 --threads 4` on Linux or `waitress` on Windows) is needed.
2. **Multi-Process Rate Limiter State:** As noted in `app/services/rate_limit.py`, the in-memory `RateLimiter` is per-process. Running 4 Gunicorn workers would allow `4 × RUN_LIMIT_PER_MINUTE` runs per user unless backed by a shared store like Redis.
3. **Performance & Memory Profiling:** There are **no** profiling benchmarks (`cProfile`, `tracemalloc`, or load tests via Locust/k6) in the repository.

---

## 5. Concrete Security Practices & Threat Model

### Implemented Mitigations
1. **SQL Injection Prevention:** All queries use PyMySQL `%s` parameterisation (`app/database.py`, `app/models/base_model.py`). Dynamic table/column names in `BaseModel` are strictly validated against class-level `COLUMNS` whitelists (`_check_columns`).
2. **Salted Password Hashing & Credential Lifecycle:** `User.create()` and `User.set_password()` use `werkzeug.security.generate_password_hash()` (salted `scrypt` in Werkzeug 3.x). Admin-created accounts use `secrets.token_urlsafe(9)` and enforce `must_change_password` via `require_password_change()` before-request hook. Generic login errors (`"Wrong email or password."`) prevent email enumeration.
3. **Session & CSRF Protection:** `SESSION_COOKIE_HTTPONLY = True`, `SESSION_COOKIE_SAMESITE = "Lax"`, `SESSION_COOKIE_SECURE = (APP_ENV == "production")`. `session.clear()` on login prevents session fixation; logout is `POST`-only. `Flask-WTF` `CSRFProtect` is enabled globally.
4. **Input Sanitisation & Access Control:**
   - Strict type/range validation (`parse_number`, `parse_datetime`, `json_body()`).
   - Ownership & role checks (`@role_required`, `find_owned()`, `active_session()`).
   - Open-redirect protection on `next_url` (`next_url.startswith("/") and not next_url.startswith("//")`).
   - Path-traversal protection on avatar files (`os.path.basename`).
   - Jinja2/MarkupSafe HTML auto-escaping against XSS.
5. **Untrusted Code Execution Isolation:** Judge0 runs with `X-Auth-Token`, no network access, process/memory/CPU caps, and `MAX_BATCH_SIZE = 20`.

### Threat Model & Remaining Gaps

| Threat | Likelihood / Impact | Implemented Mitigation | Remaining Gap / Action Needed |
| :--- | :--- | :--- | :--- |
| **Brute-force login** | Medium / High | Generic error message (`401`), min 8-char password | **Missing:** Add `RateLimiter` (by IP + email) on `POST /login` |
| **Sandbox DoS (fork bomb / infinite loop)** | High / High | `RateLimiter` on `/api/run` (10/min), Judge0 CPU/wall/memory/process limits | In-memory limiter resets on restart and is per-process |
| **Session hijacking over HTTP** | Medium / High | `HttpOnly`, `SameSite=Lax`, `Secure` flag in prod | **Missing:** Reverse proxy (`Caddyfile`/Nginx) TLS termination + `Strict-Transport-Security` header |
| **SQL Injection** | Low / Critical | 100% `%s` parameterised queries + `BaseModel` column whitelist | None |
| **XSS / CSRF** | Low / High | Jinja2 auto-escaping, `Flask-WTF` `CSRFProtect`, `SameSite=Lax` | Ensure any new JS `innerHTML` uses `textContent` instead |
| **Malicious image upload** | Low / Medium | Pillow format whitelist, `DecompressionBombError`, re-encode to JPEG | None |

---

## 6. Actionable Checklist to Reach Top Rubric Marks

1. **Add Connection Pooling:** Replace per-request `pymysql.connect()` in `app/database.py` with `DBUtils.PooledDB` (and document pool size vs. MySQL `max_connections`).
2. **Add Login Rate Limiting:** Apply `limiter_for(current_app, "login", ...)` in `AuthController.login()` (`app/controllers/auth_controller.py`) keyed by client IP / email.
3. **Add Caching:** Cache read-heavy lookups (e.g., `User.find_by_id` or exam/question metadata) with `Flask-Caching` or `cachetools.TTLCache`.
4. **Add Production Deployment Config:** Add a `Caddyfile` (HTTPS + HSTS) and `gunicorn` / `waitress` startup command to the repo.
5. **Run & Record Profiling Results:** Run `tracemalloc` / `cProfile` on key Flask endpoints (e.g., `/api/sessions/<id>/submit`, `/api/run`) and a concurrent load test (e.g., 50–100 simulated students) and include the measured latency (ms) and peak RSS memory (MB) in your report.

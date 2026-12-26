# AGENTS.md — CodeExam project rules

Rules for anyone (human or AI) changing this repository. The design and
its reasons are in `docs/architecture.md`; this file records how the code is written here.

## Stack

- Python 3, Flask 3, Jinja templates, plain CSS/JS.
- MySQL through **PyMySQL with hand-written SQL** — there is no SQLAlchemy, no Flask-Migrate,
  and no `flask db` workflow in this repo. The schema is `database/schema.sql`.
- Flask-WTF only for CSRF (`CSRFProtect`); forms are read from `request.form` directly.
- Judge0 for code execution (`judge0/`, `app/services/`).
- Tests: pytest.

## Layout

```
app/__init__.py        create_app() factory; registers routes and error pages
app/database.py        Database wrapper + get_db() (one connection per request)
app/auth.py            load_current_user -> g.user
app/routes/            blueprint wrapper classes (XxxRoutes.register())
app/routes/api/        JSON blueprints
app/controllers/       request handling; page controllers subclass BaseController
app/models/            BaseModel subclasses; one table per file; raw SQL
app/services/          logic that is not request handling (roster, Judge0, grading)
app/templates/         Jinja: admin, auth, errors, partials, student, teacher
app/static/            css, js, images
tests/                 pytest; conftest.py owns the test DB
```

- A page route/controller returns `render_template(...)`; an API route/controller returns
  `jsonify(...)`. Never mix the two in the same endpoint.
- Add a new blueprint by writing the class and appending it to the tuple in
  `_register_routes()` in `app/__init__.py`.
- Controllers return `(body, status)` tuples for non-200 responses and use
  `redirect()`/`url_for()` after POSTs.

## Data access

- **Always parameterise SQL** with `%s` and a params tuple. Never format user input into SQL.
- Use `db.fetch_one`, `db.fetch_all`, `db.execute`; wrap writes in `with db.transaction():`.
  Nested `transaction()` blocks join the outer one — put an update and its audit row together.
- Models implement `from_row(row)`, class-level lookups (`find_by_id`, `find_by_email`, `list_all`),
  and `create(...)`. Add `to_dict()` only with browser-safe fields — never `password_hash`.
- Times are stored and compared in UTC (`init_command` sets the session time zone).
- Normalise emails to `strip().lower()` on both read and write.

## Security rules (non-negotiable)

- Every POST goes through CSRF protection; tests disable it via `WTF_CSRF_ENABLED=False`.
- Session cookie stays HttpOnly and SameSite=Lax; `SESSION_COOKIE_SECURE` is on in production.
- Login failures return one generic message so accounts cannot be enumerated.
- After login, only redirect to `next` when it starts with a single `/` (no `//`, no absolute URLs).
- Never trust the client for deadlines, scores, or roles — recompute server-side.
- Templates auto-escape; do not introduce `|safe` on user-provided content.
- Secrets come from `.env` via `config.py`; never commit real credentials or `.env`.
  `SECRET_KEY` is required and `create_app()` must fail loudly without it.
- Logout and state-changing actions are POST only.

## Style

- Module docstring first, one short sentence. Comments explain *why* and cite the user story
  (e.g. `US-21`) when relevant; keep them sparse.
- `snake_case` files and functions; classes are `XxxController`, `XxxRoutes`, `XxxApi`.
- Small functions, early returns, no clever one-liners. Match the surrounding file.
- Shared page helpers go in `BaseController`; shared non-request logic in `app/services/`.
- Error messages shown to users are plain and do not leak internals.
- Do not add a dependency for something the standard library or an existing package does.

## Tests

- Run `pytest` from the repo root. `pytest.ini` sets `testpaths = tests` and `pythonpath = .`.
- `tests/conftest.py` drops and recreates `codeexam_test` from `database/schema.sql` for every
  test, so tests may assume an empty database.
- Use the existing fixtures: `app`, `client`, `make_user(role)`, `user_id(PERSON)`, and the
  `TEACHER` / `STUDENT` / `ADMIN` constants.
- Every new endpoint needs: happy path, unauthorised/wrong-role (403), and validation-failure tests.
- Never point tests at the dev or production database. The test DB name must end in `_test`.
- Unit-test pure logic without Flask; integration-test the full request path.

## Git

- Branches: one per user story, made from `dev` and merged back into `dev` through a pull request.
  `main` only receives a release from `dev` at the end of each sprint.
- Commits use Conventional Commits: `feat(grading): add partial credit scoring`,
  `fix(sessions): use server clock for deadline`.
- Name the user story (e.g. `US-26`) in the PR. One review from someone who did not write the code.
- Keep changes scoped; do not opportunistically reformat unrelated files.

## Before you say you are done

1. `pytest` passes.
2. No secrets, debug prints, or commented-out code left behind.
3. New routes are registered and reachable; new templates extend the right base.
4. Database changes are reflected in `database/schema.sql` and any migration path.

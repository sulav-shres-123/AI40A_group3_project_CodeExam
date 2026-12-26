# Contributing

How we work on CodeExam. To set the project up on your computer, follow the [README](README.md#run-it-on-your-computer).
To understand the design first, read [docs/architecture.md](docs/architecture.md).

## Making a change

1. Update `dev` and create a branch from it, named after the user story:

   ```powershell
   git switch dev
   git pull
   git switch -c US-27
   ```

2. Make the change and add tests for it (see [What to test](#what-to-test)).
3. Run `pytest`. Everything must pass.
4. Commit using [Conventional Commits](https://www.conventionalcommits.org): `type(area): what changed`.

   ```
   feat(grading): add partial credit scoring
   fix(sessions): use the server clock for the deadline
   ```

5. Push, and open a pull request **into `dev`**. Name the user story and say how you tested it.
6. GitHub runs every test on the pull request. Fix anything that fails.
7. Someone who didn't write the code reviews it, then it is merged.

`main` receives a release from `dev` at the end of each sprint. Nobody commits to it directly.

Keep a pull request to one subject. Don't reformat files you aren't changing.

## Where code goes

| To add | Put it in |
|---|---|
| A URL | `app/routes/`, or `app/routes/api/` if it returns JSON. Register a new class in `_register_routes()` in `app/__init__.py` |
| Reading a request and choosing the reply | `app/controllers/`, in a class that extends `BaseController` |
| An exam rule or calculation | `app/services/` |
| A query on one table | That table's class in `app/models/`, which extends `BaseModel` |
| A page | `app/templates/`, extending the right role's `_layout.html` |
| Background work | `worker/` |

A page route returns HTML and an API route returns JSON. One endpoint never does both.

## Rules that are never broken

**Data**

- Pass values to SQL with `%s` and a tuple. Never build SQL from what a user typed.
- Wrap writes in `with db.transaction():`. Put a change and its audit row in the same block.
- Store and compare times in UTC, using `app/services/clock.py`.
- `to_dict()` returns only what a browser may see. It never includes `password_hash`.

**Security**

- Never trust the browser for a deadline, a score or a role. Work it out on the server.
- Hidden tests never appear in a reply to a student. Send only how many there are.
- Every action that changes something is a POST, PUT, PATCH or DELETE with a CSRF token.
- Never use `|safe` on something a user wrote.
- Never commit `.env`, passwords or keys.

**Fairness**

- No similarity score, integrity event or AI reply may change a grade. A teacher decides.
- A fault in our system never gives a student a score of 0.

## Changing the database

1. Edit `database/schema.sql`, which builds a new database.
2. Add a dated file to `database/patches/` for databases that already exist.
3. Add the change to `database/local_setup.py`, so teammates' databases update themselves.
4. Update [docs/database.md](docs/database.md).

## What to test

Each new endpoint needs at least three tests: it works, the wrong person is refused (403), and bad input
is refused (400). The fixtures and the full approach are in [docs/testing.md](docs/testing.md).

## Style

- Names: `snake_case` for files and functions, `ExamController` and `ExamRoutes` for classes.
- Start each module with a short docstring. Comments explain *why*, not *what*.
- Prefer small functions and early returns. Match the file you are in.
- Tell users what went wrong in plain words, without internal details.
- Don't add a package for something Python or an existing package already does.

## Before you ask for a review

- [ ] `pytest` passes
- [ ] New behaviour has tests
- [ ] No passwords, debug output or commented-out code
- [ ] `docs/api.md` and `docs/database.md` match the change (a test checks this)
- [ ] A user-visible change is listed in [CHANGELOG.md](CHANGELOG.md)

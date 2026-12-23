# Fixing the broken `dev` after PR #95 (US-33)

Date: 23 Dec 2026

## Short version

PR #95 (US-33, student-authored practice questions) was merged into `dev` on 22 Dec with
unresolved merge conflicts in 9 files. Since then `dev` does not start: `app/__init__.py`
has conflict markers in it, so Python stops with a `SyntaxError` and every page and every
test fails. The schema file also had two copies of the homework tables, so building a fresh
database failed too.

This fix resolves all the conflicts, keeps every US-33 feature (student practice questions,
teacher moderation, the teacher "Assign homework" page), and removes a second, duplicate
homework system that came in with the same branch. Nothing else on `dev` changes.

## What happened

| When (22 Dec) | What |
|---|---|
| 22:25 | Commit `9ec9ffa` "Resolve merge conflicts" merged `dev` into the US-33 branch. Git had reported conflicts; the files were committed with the conflict markers (`<<<<<<<`, `=======`, `>>>>>>>`) still inside them. |
| 22:28 | PR #95 was merged into `dev` three minutes later, without the tests being run. |

The markers were left in 9 files, 49 conflict blocks in total:

| File | Blocks | What the two sides were |
|---|---|---|
| `app/__init__.py` | 1 | US-33 registered only the homework API; `dev` also registers the discussion and AI hint APIs. |
| `app/controllers/api/homework_api.py` | 8 | Two different homework APIs written separately. |
| `app/controllers/student_controller.py` | 2 | Two versions of `homework()` and `practice()`; `dev` also has `practice_set()`. |
| `app/models/homework_assignment.py` | 6 | Two versions of the same model. |
| `app/routes/api/homework_api_routes.py` | 3 | Two sets of homework API URLs. |
| `app/static/js/exam_workspace.js` | 11 | Two ways of running homework in the shared editor. |
| `app/templates/student/exam_workspace.html` | 12 | Same as above, in the page template. |
| `tests/test_homework.py` | 2 | Tests for each homework version. |
| `tests/test_base_classes.py` | 4 | Model, route and URL lists from both sides. |

A conflict marker in a Python file is a syntax error, so the app cannot even be imported.
`dev` already had a test for exactly this (`tests/test_no_conflict_markers.py`, added with
US-35); it would have failed if the suite had been run before merging.

### The cause: two homework systems for the same tables

`dev` already had homework from US-31/32 (`homework_assignments`, `homework_questions`,
`homework_snapshots` for drafts, and `practice_attempts.homework_id` for attempts). The
US-33 branch, which started before that work was merged, built its own homework feature too:
different models (`HomeworkDraft`, `HomeworkAttempt`), different tables (`homework_drafts`,
`homework_attempts`), a different API and different editor code.

Both sides created the same files, so Git could not combine them and reported conflicts.

One problem did not show up as a conflict. In `database/schema.sql` the two homework blocks
sat in different places, so Git kept both of them without complaint. The schema then created
`homework_assignments` and `homework_questions` twice, so building a fresh database (which
every test does) failed with "table already exists". The patch
`database/patches/2026-12-22_homework.sql` had the same problem: it creates
`homework_assignments` again, so it fails on any database that already has `dev`'s homework
tables.

## How it was resolved

**Rule used:** for homework, keep `dev`'s version, because the schema, the student pages, the
workspace, AI hints (US-35) and the existing tests are all built on it. Keep everything else
that US-33 added.

### Kept from US-33 (unchanged)

- Students write practice questions: `/practice/new`, `app/services/practice_questions.py`,
  `app/templates/practice/author.html`, the "Submit a question" links.
- Teacher moderation queue: `/teacher/practice/moderation`, `practice_moderation.html`, the
  sidebar link, `questions.moderation_status` and `rejection_reason`, and
  `database/patches/2026-12-22_practice_moderation.sql`.
- The teacher "Assign homework" page (`/homework/new`, `/homework/<id>/edit`,
  `homework_form.html`, `app/services/homework.py`). It only uses methods that `dev`'s
  `HomeworkAssignment` also has (`create`, `set_questions`, `list_for_teacher`, `questions`,
  `question_ids`), so it now saves into the shared homework tables, and the student sees the
  homework straight away.
- `tests/test_practice_moderation.py` and the US-33 entries in `tests/test_base_classes.py`.

### Changed

| File | Change |
|---|---|
| The 9 conflicted files | Every conflict block resolved to the `dev` side. `student_controller.py` keeps US-33's `practice_new()` and its helpers. `test_base_classes.py` keeps US-33's new URLs (`practice_new`, `practice_moderation`, `moderate_question`, `homework_new`, `homework_edit`). |
| `app/static/js/exam_workspace.js`, `app/templates/student/exam_workspace.html` | Restored to `dev`'s version. Besides the conflict blocks, the US-33 homework mode had left lines outside them that only work with the removed API, including a stray `{% endif %}` that broke the template structure. |
| `database/schema.sql` | Removed the second copy of `homework_assignments` and `homework_questions` and the unused `homework_drafts` and `homework_attempts` tables. The moderation columns stay. |
| `app/templates/student/practice.html` | Removed a second "Assigned homework" card. It read a template variable the page no longer gets, so it always said "No homework assigned" right above the real list. |

### Removed (only used by the duplicate homework system)

- `app/models/homework_draft.py`, `app/models/homework_attempt.py`
- `database/patches/2026-12-22_homework.sql` (it cannot run on a database that has `dev`'s
  homework tables)

### Added

- `tests/test_teacher_homework_form.py`: the teacher homework form tests from the US-33
  branch. They used to be in `test_homework.py`, which is now `dev`'s version. There is also
  a new test that a homework created on the teacher page shows up for an enrolled student and
  opens in the editor.

## Checks

- No conflict markers left (`tests/test_no_conflict_markers.py` passes).
- The app starts and registers all 117 routes.
- Every GET page, as admin, teacher and student, against the local dev database: no server
  errors.
- The tests for the affected areas (markers, base classes, homework, practice, moderation,
  pages, AI hints): 308 passed.
- Full test suite: 1215 passed, 10 skipped (the skips are the real Judge0 sandbox tests,
  which need Judge0 running). The new `tests/test_teacher_homework_form.py`: 5 passed.

## What each teammate needs to do after pulling

1. `git pull` on `dev`.
2. Start the app once (`python run.py`). On start it adds the two new `questions` columns
   (`moderation_status`, `rejection_reason`) to your local database. Or apply
   `database/patches/2026-12-22_practice_moderation.sql` by hand.
3. Don't apply `2026-12-22_homework.sql` (it was removed). If you already have
   `homework_drafts` or `homework_attempts` tables locally, nothing uses them and you can
   drop them.

## How to avoid this next time

- After resolving conflicts, check that no markers are left before committing:
  `git diff --check` and `git grep -n "^<<<<<<<"` should both print nothing.
- Run `pytest` (or at least `pytest tests/test_no_conflict_markers.py` and start the app)
  before pushing a merge.
- Get a review before merging a PR into `dev`, and don't merge while tests fail.
- If a branch is open for a while, merge `dev` into it often so overlaps (like the two
  homework systems) show up early, while they are still small.

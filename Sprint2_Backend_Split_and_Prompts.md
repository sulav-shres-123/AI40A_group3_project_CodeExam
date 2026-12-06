# CodeExam – Sprint 2 Backend: Who Does What, and a Prompt for Each Story

- For: Prashna and Aashish (Sprint 2 backend)
- Sprint 2: 29 Nov – 4 Dec 2026
- Background and full contracts: `Backend_Roadmap.md`
- Each prompt in section 4 is written to paste into an AI coding assistant (Claude Code, Copilot Chat, etc.) **inside the repo folder**. Paste the **common context** (4.0) first, then the story prompt.
- **The assistant may edit files and run tests on its own. You do all the git work** (branch, commit, push, PR), following section 5. This keeps every commit under your name, with no AI listed as a contributor.

---

## 1. The split

In Sprint 2 the backend pair is **Prashna and Aashish** (Prashna moves over from frontend):
- **Prashna** takes the **teacher/exam side**: exams, questions and test cases. This code already exists from US-02/04/05 (written by Sulav/12mmk), so every story here extends files that are already there and come with tests to copy. That makes it the easiest side to pick up. Prashna also built the login page, so the frontend contracts will be familiar. Ask Sulav when something in that code is unclear.
- **Aashish** built users, login and the sandbox (US-01/11/21), so Aashish takes the **users, classes and student side**.

**For Prashna, before the first story:** read `BACKEND_GUIDE.md` sections 3 and 5 (folder structure, how a request flows), then `app/models/question.py`, `app/controllers/api/question_api.py` and `tests/test_questions_api.py`. US-06 follows exactly the same pattern. Run `pytest` once to check that your venv and MySQL work.

| | Prashna (exam side) | h | Aashish (users and student side) | h |
|---|---|---|---|---|
| Carry-over | Merge `US-5-backend` → `dev` | 0.25 | Merge `US-21` → `dev` (fix conflict) | 0.5 |
| Carry-over | US-04 rules (points, renumber, total, edit warning) | 1 | **US-29** classes, users, audit log | 3 |
| Carry-over | | | **Foundation PR**: `exam_classes`, `exam_sessions`, `clock`, `exam_access` | 1 |
| Carry-over | | | US-01 register, US-11 cookie test | 1.75 |
| Sprint 2 | **US-06** Hidden tests | 3 | **US-07** Roster upload | 3 |
| Sprint 2 | **US-03** Edit/archive/delete exam | 2.5 | **US-12*** Instructions & start exam | 6.5 |
| Sprint 2 | **US-10** My exams | 2 | **US-13** Question navigation | 1.5 |
| Sprint 2 | **US-08*** Assign, publish & schedule | 7 | | |
| **Total** | | **15.75** | | **17.25** |

Aashish has a bit more because US-29 is a Sprint 1 leftover that blocks everyone. If Aashish falls behind, Prashna takes **US-13** (it builds on Prashna's US-06 code anyway). If Prashna gets stuck on US-08* (the biggest story), Aashish can take the audit-log and class-delete parts, since Aashish wrote US-29.

## 2. Who waits for whom

| Needs | From | Why |
|---|---|---|
| Prashna's US-03 | Aashish's foundation PR (`exam_sessions`) | "Has anyone started?" check |
| Prashna's US-08 | Aashish's US-29 (`classes`) + foundation PR (`exam_classes`, `exam_access`) | Assign classes, 403 rule |
| Prashna's US-10 | Prashna's US-08 | List shows assigned classes |
| Aashish's US-07 | Aashish's US-29 | Roster goes into a class |
| Aashish's US-12 | Aashish's foundation PR + Prashna's US-08 (only published exams can start) | |
| Aashish's US-13 | Prashna's US-06 (`to_student_dict`) + Aashish's US-12 | |

**The key point:** the 403 access helper (`exam_access.py`) and the clock go in Aashish's **foundation PR**, not in US-08. That way US-12 never waits for US-08's code. It only needs exams to be *published* to test, and the tests can set `status = 'published'` directly.

## 3. Day by day

| Day | Prashna | Aashish |
|---|---|---|
| Sun 29 Nov | Merge US-05 (or ask Sulav to, since it's his branch) · read the code (see section 1) · US-04 rules · start **US-06** | Merge US-21 · start **US-29** |
| Mon 30 Nov | Finish **US-06** · start **US-03** (on top of the foundation PR once it's pushed) | Finish **US-29** · **foundation PR** (push early, tell Prashna) · **US-07** |
| Tue 1 Dec | Finish **US-03** · start **US-08*** | Finish **US-07** · US-01 register · US-11 test |
| Wed 2 Dec | Finish **US-08*** · **US-10** | Start **US-12*** (sessions model, start endpoint) |
| Thu 3 Dec | Review Aashish's PRs · help with US-12 tests | **US-12*** instructions, student list, tests |
| Fri 4 Dec | Buffer · update tracker | **US-13** · buffer |

**Each PR:** one teammate reviews it (Prashna reviews Aashish's and the other way round. For Prashna's first PRs, also ask Sulav to look, since it's his code being extended), then it's merged into `dev`. Pull `dev` before starting each new branch.

Branches (you create them from an up-to-date `dev`): `US-04`, `US-06`, `US-03`, `US-10`, `US-08` + `US-08-backend` (Prashna) · `US-29`, `foundation-sessions`, `US-07`, `US-01-backend`, `US-11`, `US-12` + `US-12-backend`, `US-13` (Aashish).

---

## 4. Prompts

### 4.0 Common context (paste this first, every time)

```text
You are helping me build one user story in CodeExam, a Flask coding-exam platform.
The repo is the current folder. Read before you write.

STACK AND LAYOUT
- Python + Flask with Jinja templates (no React). MySQL 8 through PyMySQL (no ORM, no SQLAlchemy).
- MVC: app/models/ (one class per table, raw SQL), app/controllers/ and app/controllers/api/
  (JSON endpoints), app/routes/ and app/routes/api/ (Blueprint classes with a register() method),
  app/services/ (logic that isn't tied to one table).
- New route classes must be registered in _register_routes() in app/__init__.py.
- app/database.py: Database with fetch_one, fetch_all, execute and transaction() (a context manager).
  Models reach it through BaseModel (app/models/base_model.py).
- app/auth.py: login_required, role_required("teacher"), admin_required. Use these on every route.
- app/controllers/api/helpers.py: error(message, status, fields), parse_datetime, parse_number.
  Reuse them.
- database/schema.sql is the full schema. The test suite rebuilds a throwaway codeexam_test
  database from it for every test. New tables go at the end of schema.sql. Also put the same
  SQL in database/patches/<date>_<name>.sql so teammates can update their local database.
- Tests: pytest. Read tests/conftest.py for the client, app and login fixtures, and copy the
  style of tests/test_exams_api.py and tests/test_questions_api.py.

FIRST, READ THESE FILES so your code matches the existing style:
app/__init__.py, app/auth.py, app/database.py, app/models/base_model.py, app/models/exam.py,
app/models/question.py, app/models/user.py, app/controllers/api/helpers.py,
app/controllers/api/exam_api.py, app/controllers/api/question_api.py,
app/routes/api/exam_api_routes.py, database/schema.sql, tests/conftest.py,
tests/test_exams_api.py. Also read any file the story prompt names.

API CONVENTIONS
- JSON in, JSON out. Errors: {"errors": {"field": "message"}}. 400 bad input. 403 wrong role or
  someone else's item. 404 missing item. 409 "not allowed in the current state".
  A visitor who isn't logged in is redirected to login (or gets 401 for JSON, whatever auth.py
  already does).
- Ownership: a teacher can only touch their own exams, questions, tests and classes. Admins can
  see everything.
- Time: never trust a time sent by the browser. Always use the server clock. If
  app/services/clock.py exists, use clock.now() (UTC), so tests can patch it.

PROJECT RULES THAT MUST NEVER BREAK
- Hidden tests (is_hidden = true) never appear in any student-facing response. Only their count.
- The server sets an exam session's started_at and deadline_at.
  deadline = min(start + duration x multiplier + extra_minutes, exam close time).
  One session per student per exam. Resuming never adds time.
- Exam lifecycle: draft -> published -> closed, plus archived. Unpublish, delete, or changing the
  duration/window is allowed only until the first student session exists. After that, only archive.
- Publishing needs at least one assigned class and at least one question with a hidden test.
- A student outside an exam's assigned classes gets 403. No question content before the open time.
- The audit_log table is append-only (insert and read, never update or delete).
- Escape all user text in templates. Never use |safe on user text.
- Passwords are always hashed and never returned in a response.

YOUR AUTHORITY
- You MAY create, edit and delete files in this repo, and run pytest and other read-only
  commands (git status, git diff, git log), without asking me each time.
- Stay inside the files this story needs. Ask me first before deleting a file that already
  existed, changing requirements*.txt, or editing .env.
- You may NOT run git add, git commit, git push, git merge, git rebase, git reset, git stash,
  git checkout/switch, or create or delete branches. I do all git work myself, so the commits
  are mine.
- Never add "Co-Authored-By" lines, AI credit lines or tool names anywhere (code, comments, docs,
  commit messages).

HOW TO WORK
1. Run git status and git branch --show-current. If the branch isn't the one the story prompt
   names, or there are uncommitted changes you didn't make, STOP and tell me.
2. Read the files above, then tell me your plan in a few lines (files to add or change, and why).
3. Make the changes in small steps that follow the existing patterns. Don't refactor unrelated
   code. Don't rename existing functions.
4. Write the tests listed in the story prompt, plus the usual refusals: visitor, wrong role,
   another teacher's item, missing item.
5. Run pytest (all of it, not just the new file) and fix failures until everything passes.
6. At the end, give me:
   - the list of changed and added files, with a one-line summary each
   - the pytest result (number passed, failed, skipped)
   - anything you weren't sure about or left as a TODO
   - the exact git commands for me to run, step by step, using the branch name from the story
     prompt: git status, git add <the files you changed, named one by one, never "git add .">,
     git commit -m "<message>", git push -u origin <branch>
   - a commit message in the form "US-NN: <what it does>" (no AI credit line)
```

---

## Prashna's prompts

### 4.1 US-04 rules (carry-over · ~1 h · branch `US-04`)

```text
STORY: US-04 Add, Edit or Delete Questions, finishing the remaining rules. The add, edit and
delete API already exists (app/controllers/api/question_api.py, app/models/question.py,
tests/test_questions_api.py).

DO THESE FOUR THINGS:
1. Whole-number points. In question_api.py, points are checked with
   _positive(..., "points", maximum=1000), so 1.5 is accepted. Make points a positive whole
   number (pass integer=True). 0, -1 and 1.5 must be rejected with 400 and an error on "points".
2. Renumber after a delete. In Question.delete, inside the same transaction, first read the
   question's exam_id and position, delete it, then run
   UPDATE questions SET position = position - 1 WHERE exam_id = %s AND position > %s
   so positions stay 1..N with no gaps.
3. Exam total. Add Question.total_points(exam_id) using COALESCE(SUM(points), 0). Return
   "exam_total" in the JSON of the add, edit and delete responses. Keep every existing field.
   Delete may need to return 200 with {"exam_total": ...} instead of 204. If you change the
   status code, update the existing tests and tell me.
4. Edit warning after the exam opens. If the exam's opens_at is set and is earlier than the
   server's current time, refuse the edit with 409 and
   {"errors": {"confirm": "The exam has opened. Send confirm: true to edit anyway."}}.
   Accept the edit when the JSON body has "confirm": true. Don't save "confirm" as a field.
   Use app/services/clock.py's now() if it exists. Otherwise use datetime.utcnow() in one
   small helper so it's easy to patch in tests.
Leave a comment "# TODO(US-18): refuse delete once submissions exist" in the delete path.
Don't build that yet.

TESTS (add to tests/test_questions_api.py):
- points 0, -1 and 1.5 -> 400
- add 4 questions, delete the 2nd -> positions are 1, 2, 3
- exam_total is correct after add, edit and delete
- editing a question of an exam whose opens_at is in the past -> 409. The same edit with
  "confirm": true -> 200.
- every existing test still passes
```

### 4.2 US-06 Add Hidden Tests (~3 h · branch `US-06`)

```text
STORY: US-06 Add Hidden Tests.
"As a teacher, I want to add hidden test cases so that grading checks cases students cannot
hard-code."

ALREADY THERE (from US-05): the test_cases table with is_hidden, app/models/test_case.py,
app/controllers/api/test_case_api.py, app/routes/api/test_case_api_routes.py,
tests/test_test_cases_api.py. Teachers can already create a test with "is_hidden": true.
Read these files first.

BUILD:
1. GET /api/questions/<question_id>/tests: owner teacher only (another teacher 403, student 403).
   Returns every test of the question in position order, hidden ones included, each with
   is_hidden.
2. TestCase.hidden_count(question_id) -> int.
   Check TestCase.visible_for_question(question_id) exists, and that it only returns
   is_hidden = false rows.
3. Question.to_student_dict() on the Question model. This is the ONLY way a question may be
   sent to a student. It returns:
   id, title, statement, starter_code, points (as a number),
   sample_tests: [{id, stdin, expected_output}] for visible tests only,
   hidden_test_count: int.
   It must not include is_hidden rows, cpu_limit, memory_limit, author_id or any hidden test
   data. Add a short docstring saying it is the student view and must never include hidden tests.
4. Exam.publish_problems() on the Exam model returns a list of human-readable strings,
   empty if the exam's questions are publishable. For now it checks:
   "The exam has no questions." and "Question N has no hidden test." (N = position).
   Whoever builds US-08 adds the class and window checks later, so keep it easy to extend.
   No route for it yet.

TESTS (tests/test_hidden_tests.py):
- a teacher creates one visible and one hidden test -> GET /api/questions/<id>/tests shows both,
  with the right is_hidden
- student -> 403, another teacher -> 403, visitor -> refused, missing question -> 404
- to_student_dict(): has hidden_test_count == 1 and one sample test. Serialise it with
  json.dumps and assert the hidden test's stdin and expected_output strings don't appear
  anywhere (use distinctive strings like "SECRET_INPUT_123").
- publish_problems(): an exam with no questions reports "no questions". An exam where question 2
  has only visible tests reports "Question 2 has no hidden test". An exam where every question
  has a hidden test returns [].
```

### 4.3 US-03 Edit, Archive or Delete Exam (~2.5 h · branch `US-03`, after the foundation PR is in `dev`)

```text
STORY: US-03 Edit, Archive or Delete Exam.
"As a teacher, I want to edit, archive or delete an exam so that I can correct mistakes before it
opens and keep my exam list organised."

NEEDS: the exam_sessions table (from the foundation PR) and Exam.has_started(). If has_started
doesn't exist, add it to app/models/exam.py: it returns True if any row exists in
exam_sessions for this exam. Add a comment that US-18 must also check submissions.

ENDPOINTS (owner teacher only. Another teacher 403, student 403, missing 404):
- GET  /api/exams/<id>: the exam, its questions (teacher view, in position order), plus
  "can_delete": bool and "locked_fields": [] or ["duration_minutes", "opens_at", "closes_at"].
- PATCH /api/exams/<id>: any of title, duration_minutes, opens_at, closes_at.
  Use exactly the same validation as POST /api/exams (US-02). If that validation lives inside the
  create method, move it into a shared function first, without changing its behaviour.
  An empty body -> 400. Once has_started() is true, changing duration_minutes, opens_at or
  closes_at -> 409 with an error on that field. The title can still change.
  Status can't be changed through PATCH.
- DELETE /api/exams/<id>: 204. If has_started() -> 409
  {"errors": {"exam": "Students have started this exam. Archive it instead."}}.
  Questions and tests are deleted by ON DELETE CASCADE. Check that.
- POST /api/exams/<id>/archive: sets status 'archived' (allowed in any state). Returns the exam.
- POST /api/exams/<id>/unarchive: sets 'draft' if never started, otherwise 'closed'.

Add the routes to app/routes/api/exam_api_routes.py and the handlers to the existing exam API
controller.

TESTS (tests/test_exam_edit_api.py). To create a session in a test, insert a row into
exam_sessions directly with SQL (student_id from a seeded student, started_at and deadline_at
any valid times):
- edit title and duration before any session -> 200 and saved
- after a session exists: changing duration -> 409, changing the title -> 200
- close before open on PATCH -> 400 (same rule as create)
- delete without a session -> 204, and its questions are gone. With a session -> 409.
- archive -> status 'archived'. Unarchive with no session -> 'draft', with a session -> 'closed'.
- GET shows can_delete false and the locked_fields once a session exists
- another teacher -> 403 on every endpoint, student -> 403, missing exam -> 404
```

### 4.4 US-08* Assign, Publish & Schedule Exam (~7 h · branch `US-08-backend` from `US-08`)

```text
STORY: US-08 Assign, Publish & Schedule Exam.
"As a teacher, I want to assign an exam to my classes and publish it to open automatically,
with the option to unpublish, so that only the right students can sit it and I don't need to be
online at the start time."

NEEDS (already in dev): classes and class_students (US-29), exam_classes and exam_sessions,
app/services/clock.py, app/services/exam_access.py (foundation PR), Exam.has_started(),
Exam.publish_problems() (US-06), AuditLog model (US-29). Read them first.

ENDPOINTS (owner teacher only. Another teacher 403, student 403, missing 404):
1. PUT /api/exams/<id>/classes  body {"class_ids": [1, 4]}
   Replaces the assigned classes in one transaction. Every id must exist and belong to this
   teacher: unknown id -> 400, another teacher's class -> 403. Duplicates in the list are
   ignored. If has_started() is true -> 409 (changing classes would strand students).
   Returns {"class_ids": [...]}.
2. GET /api/exams/<id>/publish-check
   Returns {"can_publish": bool, "problems": [str, ...]}.
3. POST /api/exams/<id>/publish
   Only from 'draft' (otherwise 409). If publish_problems() isn't empty -> 409
   {"errors": {"publish": "..."}, "problems": [...]}. Otherwise status -> 'published'.
4. POST /api/exams/<id>/unpublish
   Only from 'published' (otherwise 409). If has_started() -> 409. Otherwise -> 'draft'.

EXTEND Exam.publish_problems() so it also reports:
- "Assign at least one class."
- "Set the open and close time." (US-02 lets drafts leave them empty)
- "The close time must be after the open time."
Keep US-06's question and hidden-test checks. CLAUDE.md's minimum is "at least one question with a
hidden test". The team plans to require a hidden test on EVERY question. Keep that behaviour, and
note it in a comment so it's easy to relax.

ACCESS:
- Use app/services/exam_access.py (check_student_access). Don't write a second copy of the rule.
  If something is missing (for example "no question content before opens_at"), add it there
  and tell me.

AUDIT: write an audit_log row for class assignment ('exam.classes_set', details with the ids),
publish ('exam.published') and unpublish ('exam.unpublished'), with actor_id = current teacher.

CLASS DELETE: US-29's DELETE /api/classes/<id> must give 409 "This class has exams assigned."
when exam_classes has rows for it. The FK is ON DELETE RESTRICT, so either check first or catch
the IntegrityError. Make sure that test exists. If not, add it here.

TESTS (tests/test_publish_api.py):
- assign own classes -> 200. Another teacher's class -> 403. Unknown id -> 400.
- publish-check on an empty draft lists the class, window, question and hidden-test problems
- publish with any problem -> 409 with problems. A fully valid exam -> 'published'.
- publish when already published -> 409
- unpublish -> 'draft'. Unpublish after a session row exists -> 409.
- changing classes after a session exists -> 409
- check_student_access: a student in an assigned class is allowed, one outside gets 403, and a
  draft exam is refused for students
- each action writes the right audit_log row
- deleting a class that's assigned to an exam -> 409
```

### 4.5 US-10 View My Exams (~2 h · branch `US-10`, after US-08)

```text
STORY: US-10 View My Exams.
"As a teacher, I want to see all my exams with their current status so that I know what needs
attention."

ENDPOINT: GET /api/exams  (teacher or admin. Student 403.)
Optional query: ?status=draft|published|closed|archived. Unknown status -> 400.
Without status: every status EXCEPT archived (archived exams show only with ?status=archived).
Teacher: only their own exams. Admin: all exams, plus teacher_name.
Response: a JSON list, each item
{"id", "title", "status", "opens_at", "closes_at", "duration_minutes",
 "classes": [{"id", "name", "section"}], "question_count", "total_points"}
Sort: opens_at ascending with empty ones last, then title.

PERFORMANCE: don't run one query per exam. Load the exams, then the classes for all of them in
one query (WHERE exam_id IN (...)) and the question counts and totals in one GROUP BY query.

POST /api/exams already exists on the same URL. Add GET to the same rule or a second rule,
without breaking POST.

TESTS (tests/test_my_exams_api.py):
- teacher A sees only their exams. Admin sees A's and B's.
- ?status=draft returns only drafts. Archived exams are hidden by default and shown with
  ?status=archived. ?status=banana -> 400.
- classes, question_count and total_points are right for an exam with 2 classes and 3 questions
- sort order: an exam with no opens_at comes last
- student -> 403, visitor -> refused
```

---

## Aashish's prompts

### 4.6 US-29 Manage Users, Classes & Sections (carry-over · ~3 h · branch `US-29`)

```text
STORY: US-29 Manage Users, Classes & Sections.
"As an admin, I want to manage users, roles, classes and sections so that the right people have
the right access and exams reach the right groups."

TABLES (add to the end of database/schema.sql and to database/patches/<date>_classes.sql):
CREATE TABLE classes (
  id INT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(120) NOT NULL, section VARCHAR(40) NOT NULL,
  teacher_id INT NOT NULL, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_classes_teacher FOREIGN KEY (teacher_id) REFERENCES users (id) ON DELETE RESTRICT,
  CONSTRAINT uq_classes_name_section UNIQUE (name, section)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE class_students (
  class_id INT NOT NULL, student_id INT NOT NULL, PRIMARY KEY (class_id, student_id),
  CONSTRAINT fk_cs_class FOREIGN KEY (class_id) REFERENCES classes (id) ON DELETE CASCADE,
  CONSTRAINT fk_cs_student FOREIGN KEY (student_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE audit_log (
  id INT AUTO_INCREMENT PRIMARY KEY, actor_id INT NULL, action VARCHAR(60) NOT NULL,
  target_type VARCHAR(40) NOT NULL, target_id INT NULL, details JSON NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_audit_actor FOREIGN KEY (actor_id) REFERENCES users (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

MODELS:
- app/models/school_class.py: SchoolClass ("class" is a Python keyword) with create,
  find_by_id, list_all, list_for_teacher, delete, add_student, remove_student, student_ids,
  has_student.
- app/models/audit_log.py: AuditLog.write(actor_id, action, target_type, target_id, details=None)
  and AuditLog.list_recent(limit). NO update or delete methods (append-only). details is stored
  with json.dumps.
- User: add list_all() and set_role(role) if they're missing.

ENDPOINTS:
Admin only (admin_required):
- GET   /api/admin/users -> [{id, name, email, role, active}] (never password_hash)
- PATCH /api/admin/users/<id> body {"role": ...} and/or {"active": true/false}
    role must be student|teacher|admin. An admin can't deactivate themselves or remove their
    own admin role (409). Each change writes audit_log:
    'user.role_changed' {"from", "to"} / 'user.activated' / 'user.deactivated'.
- POST   /api/classes {"name", "section", "teacher_id"} -> 201. All required.
    teacher_id must be an active teacher (400 otherwise). Duplicate name+section -> 400.
- DELETE /api/classes/<id> -> 204, audit 'class.deleted'. (US-08 later adds a 409 if exams are
    assigned. Leave "# TODO(US-08): refuse if exam_classes has rows".)
- POST   /api/classes/<id>/students {"student_id"} -> 200. Must be a user with role student
    (400 otherwise). Adding twice doesn't duplicate. Audit 'class.student_added'.
- DELETE /api/classes/<id>/students/<student_id> -> 204, audit 'class.student_removed'.
- GET    /api/admin/audit-log?limit=50 -> latest rows (admin only).
Teacher or admin:
- GET /api/classes: an admin sees all classes, a teacher sees only their own ("My Classes").
  Each item has {id, name, section, teacher_id, student_count}.
- GET /api/classes/<id>: the class with its students. The owner teacher or an admin. Another
  teacher 403.
Pages (bare templates extending base.html, the frontend styles them later):
- GET /admin/users and GET /admin/classes (admin only), each just a heading and a table filled
  from the template variables. Escape everything.

Register the new route classes in app/__init__.py.

TESTS (tests/test_admin_users_api.py, tests/test_classes_api.py):
- every admin route: teacher 403, student 403, visitor refused
- PATCH role writes an audit row with actor_id, from and to. Deactivate -> that user can no
  longer log in. An admin deactivating themselves -> 409.
- GET /api/admin/users never includes password_hash
- create class: missing field -> 400, a non-teacher teacher_id -> 400, duplicate -> 400
- add a non-student -> 400. Adding the same student twice -> still one row.
- a teacher's GET /api/classes shows only their own. Another teacher on GET /api/classes/<id> -> 403.
- audit_log rows exist for every change
```

### 4.7 Foundation PR: sessions table, clock, exam access (~1 h · branch `foundation-sessions`, after US-29 is in `dev`)

```text
TASK: a small shared PR that US-03, US-08, US-12 and US-13 all build on. No user-facing
endpoints. Keep it small and well tested so it can be merged fast.

1. TABLES (end of database/schema.sql and database/patches/<date>_exam_classes_sessions.sql):
CREATE TABLE exam_classes (
  exam_id INT NOT NULL, class_id INT NOT NULL, PRIMARY KEY (exam_id, class_id),
  CONSTRAINT fk_ec_exam FOREIGN KEY (exam_id) REFERENCES exams (id) ON DELETE CASCADE,
  CONSTRAINT fk_ec_class FOREIGN KEY (class_id) REFERENCES classes (id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE exam_sessions (
  id INT AUTO_INCREMENT PRIMARY KEY, exam_id INT NOT NULL, student_id INT NOT NULL,
  started_at DATETIME NOT NULL, deadline_at DATETIME NOT NULL,
  time_multiplier DECIMAL(4,2) NOT NULL DEFAULT 1.00, extra_minutes INT NOT NULL DEFAULT 0,
  status VARCHAR(20) NOT NULL DEFAULT 'active', submitted_at DATETIME NULL,
  CONSTRAINT uq_session_per_student UNIQUE (exam_id, student_id),
  CONSTRAINT fk_es_exam FOREIGN KEY (exam_id) REFERENCES exams (id) ON DELETE RESTRICT,
  CONSTRAINT fk_es_student FOREIGN KEY (student_id) REFERENCES users (id) ON DELETE RESTRICT,
  CONSTRAINT ck_es_status CHECK (status IN ('active', 'submitted', 'expired'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
NOTE: exams has ON DELETE RESTRICT from exam_sessions. That's intended, because an exam with
sessions can't be deleted (US-03).

2. app/services/clock.py
   def now(): returns the current UTC time as a naive datetime (matching how DATETIME columns are
   stored). One place for "now" on the whole server, so tests can monkeypatch
   app.services.clock.now. Add a docstring saying that all server-side time checks must use it.

3. Exam.has_started() in app/models/exam.py: True if exam_sessions has any row for the exam.
   Comment: "# US-18: also check submissions".

4. app/services/exam_access.py
   def check_student_access(exam, student_id, *, need_open=False):
     - the exam must exist and have status 'published' (otherwise abort 404 for students, so
       drafts are invisible)
     - the student must be in at least one class assigned to the exam, through exam_classes JOIN
       class_students (otherwise abort 403)
     - if need_open is True: clock.now() must be >= opens_at (otherwise abort 403
       "This exam hasn't opened yet")
   Also add Exam.class_ids() and Exam.is_assigned_to_student(student_id) helpers on the model.
   Use flask.abort or the existing error helper, whichever matches the codebase.

5. US-29 TODO: in DELETE /api/classes/<id>, refuse with 409 "This class has exams assigned."
   when exam_classes has rows (check first, and also catch the IntegrityError).

TESTS (tests/test_foundation.py):
- inserting two exam_sessions rows for the same exam and student fails (unique key)
- has_started() is False with no rows, True after inserting one
- check_student_access: allowed for a student in an assigned class of a published exam.
  403 outside. 404 for a draft. 403 before opens_at with need_open=True
  (monkeypatch app.services.clock.now).
- deleting a class with an exam assigned -> 409
```

### 4.8 US-07 Upload Class Roster (~3 h · branch `US-07`)

```text
STORY: US-07 Upload Class Roster.
"As a teacher, I want to upload a class roster from CSV so that I don't have to add students one
by one."

NEEDS: classes and class_students, SchoolClass and AuditLog models (US-29), User.create
(hashes passwords).

ENDPOINT: POST /api/classes/<class_id>/roster, multipart/form-data, field name "file".
Who: the class's teacher, or an admin. Another teacher 403, student 403, missing class 404.

RULES:
- The file must end in .csv (case-insensitive). Otherwise 400 {"errors": {"file": "Upload a .csv
  file."}}. No file -> 400. Set MAX_CONTENT_LENGTH = 1 MB in config.py if it isn't set, and
  turn a 413 into a JSON error.
- Decode as utf-8-sig (Excel adds a BOM). Use csv.DictReader. Header names are matched
  case-insensitively with spaces trimmed. "name" and "email" are required, and missing either
  -> 400. Extra columns are ignored. Non-UTF-8 -> 400.
- Row numbers in errors are the line number in the file (header = row 1).
- For each row: trim the name, trim and lower-case the email.
  * empty name or email -> skipped, "Missing name or email"
  * invalid email format -> skipped, "Invalid email"
  * email already seen earlier in this file -> skipped, "Duplicate in file"
  * email belongs to a teacher or admin -> skipped, "Not a student account"
  * email belongs to a student -> add to the class if not already in it -> counted as "linked"
  * new email -> create a student (role student, active 1) with a random password from
    secrets.token_urlsafe(24), add to the class -> counted as "added".
    Leave a comment that the team must decide how new students get their real password (this
    is still open).
- Everything runs in ONE database transaction. If anything unexpected fails, nothing is saved.
- Write one audit_log row: 'class.roster_uploaded', target class, details {added, linked, skipped}.
- Response 200:
  {"added": n, "linked": n, "skipped": n,
   "errors": [{"row": 5, "email": "...", "reason": "..."}]}

TESTS (tests/test_roster_api.py). Build the CSVs in memory with io.BytesIO and
client.post(..., data={"file": (BytesIO(b"..."), "roster.csv")},
content_type="multipart/form-data"):
- a mixed CSV (2 new, 1 existing student, 1 bad email, 1 duplicate, 1 teacher email) gives
  added 2, linked 1, skipped 3, with the right reasons and row numbers
- uploading the same file twice: the second time added 0, everyone linked, no duplicate rows in
  class_students or users
- a file with a BOM and headers "Name, Email " works
- roster.txt -> 400. A CSV missing the email column -> 400. No file -> 400.
- created users have role student and a hashed password (not the plain value)
- another teacher's class -> 403, student -> 403, missing class -> 404
- an audit_log row is written
```

### 4.9 US-01 Register + US-11 cookie test (carry-over · ~1.75 h · branch `US-01-backend`)

```text
STORY: US-01 Teacher Registration (only the missing part: register) and US-11 (a missing test).
Login and logout already exist: app/controllers/auth_controller.py, app/routes/auth_routes.py,
tests/test_auth.py. Read them and app/models/user.py first.

REGISTER:
- GET /register: renders app/templates/auth/register.html (create it: extends base.html, a form
  with name, email and password, a submit button, and each field's error shown under it, all
  escaped). Pass errors={} and values={}.
  Match the form style of auth/login.html (same CSRF handling if login uses Flask-WTF/CSRF).
- POST /register: form fields name, email, password.
  * name required, max 120 characters
  * email required, valid format, trimmed and lower-cased
  * password required, at least 8 characters
  * duplicate email (case-insensitive) -> "An account with this email already exists."
    Check with User.find_by_email first, and also catch the database duplicate-key error.
  * any role field in the form is ignored. Self-registration ALWAYS creates role "teacher".
  * on error: re-render with status 400, the errors dict and the typed name and email (never the
    password)
  * on success: User.create(name, email, password, role="teacher"), flash
    "Account created. Please log in.", redirect to /login
- A logged-in user opening /register is redirected to their dashboard.
- Add the "/register" rule to AuthRoutes (GET and POST).

US-11 COOKIE TEST: config.py already sets SESSION_COOKIE_HTTPONLY=True and
SESSION_COOKIE_SAMESITE="Lax". Add a test that logs in a student and asserts that the
Set-Cookie header contains "HttpOnly" and "SameSite=Lax".

TESTS (tests/test_register.py, plus the cookie test in tests/test_auth.py):
- valid registration -> redirect to /login, the user exists with role teacher, and can log in
- missing name, email or password -> 400 with that field's error
- bad email format -> 400. Password of 7 characters -> 400.
- duplicate email, also as "Teacher@CodeExam.local" -> 400
- posting role=admin still creates a teacher
- the stored password_hash isn't the plain password
- a logged-in teacher opening /register is redirected
- the session cookie has HttpOnly and SameSite=Lax
```

### 4.10 US-12* View Instructions & Start Exam (~6.5 h · branch `US-12-backend` from `US-12`)

```text
STORY: US-12 View Instructions & Start Exam.
"As a student, I want to see my available exams, read the instructions and start an exam so that
I know what is allowed and monitored before my timed session begins."

THIS IS THE MOST IMPORTANT TIME RULE IN THE PROJECT: the server sets the times, and the client
clock has no effect.

NEEDS (in dev): exam_sessions and exam_classes tables, app/services/clock.py,
app/services/exam_access.py (check_student_access), Exam.has_started(). Read them first.

BUILD:
1. app/models/exam_session.py: ExamSession with from_row, find_by_id, find_for(exam_id,
   student_id), create(...), to_dict() (id, exam_id, started_at, deadline_at, status, as ISO
   strings).
2. app/services/sessions.py:
   def compute_deadline(started_at, duration_minutes, multiplier=1, extra_minutes=0, closes_at=None):
       deadline = started_at + timedelta(minutes=duration_minutes * multiplier + extra_minutes)
       return min(deadline, closes_at) if closes_at else deadline
   (US-09 reuses this later, so keep it a pure function.)
   def start_session(exam, student_id): see the rules below.

ENDPOINTS (role student only, every one starting with check_student_access):
- GET /api/student/exams: published exams assigned to any of my classes. Each item:
  {"id", "title", "duration_minutes", "opens_at", "closes_at", "question_count",
   "total_points", "state", "session_id"}
  state is computed from clock.now() and my session:
  "submitted" (session submitted) > "in_progress" (active session) > "upcoming" (now < opens_at)
  > "closed" (now >= closes_at) > "open".
  Viewing this list creates nothing.
- GET /api/exams/<id>/instructions:
  {"title", "duration_minutes", "question_count", "total_points", "opens_at", "closes_at",
   "monitored": ["tab switches", "full-screen exits", "paste attempts"], "state"}
  Must NOT create a session and must NOT include any question content.
- POST /api/exams/<id>/start:
  * now < opens_at -> 409 "This exam hasn't opened yet." now >= closes_at -> 409 "This exam has
    closed."
  * if I already have a session: status 'submitted' -> 409 "You've already submitted this exam."
    status 'active' -> return 200 with the SAME session (no new row, deadline unchanged).
  * otherwise INSERT with started_at = clock.now() and
    deadline_at = compute_deadline(now, duration, 1, 0, closes_at) -> 201.
    If the INSERT hits the unique key (another tab started at the same moment), load the existing
    row and return it with 200. Never create a second row and never give more time.
  * ignore any started_at, deadline_at or time fields in the request body
  * response: {"session_id", "started_at", "deadline_at", "server_now", "seconds_left"}
- GET /api/sessions/<id>: my own session only (another student's -> 403, missing -> 404).
  Returns the session with "server_now" and "seconds_left" (never negative).
  server_now lets the frontend countdown (US-19) correct for a wrong client clock.

Leave the instructions PAGE (HTML) to the frontend. If you want something clickable, add a bare
template at GET /student/exams/<id>/instructions that extends base.html and shows the JSON
fields, all escaped.

TESTS (tests/test_start_exam.py). Monkeypatch app.services.clock.now for all time cases.
Build a published exam assigned to a class with the seeded student in it:
- compute_deadline: 60 min normal. Capped at closes_at. Multiplier 1.5 -> 90 min. Extra 10 -> 70.
- GET /api/student/exams lists the exam with the right state (upcoming, open, closed), and a
  student not in the class doesn't see it
- GET instructions creates no exam_sessions row and has no statement or starter code in the JSON
- start -> 201 with deadline = now + duration. Starting again -> 200, same session_id, same
  deadline_at, still one row.
- start 30 minutes before close on a 60-minute exam -> deadline_at == closes_at
- start before opens_at -> 409. Start after closes_at -> 409.
- a submitted session (set status with SQL) -> 409 on start
- sending {"started_at": "2000-01-01T00:00:00"} in the body changes nothing
- a student outside the class -> 403. A draft exam -> 404. A teacher calling start -> 403.
- GET /api/sessions/<id> of another student -> 403
```

### 4.11 US-13 Question Navigation (~1.5 h · branch `US-13`, after US-12 and US-06 are in `dev`)

```text
STORY: US-13 Question Navigation, backend part only.
"As a student, I want to move between questions using a sidebar so that I can answer in any
order." Switching without a page reload and keeping code and timer are FRONTEND work. The
backend provides the data.

NEEDS (in dev): ExamSession model and sessions service (US-12), Question.to_student_dict()
(US-06), clock.now(). Read them first.

ENDPOINTS (role student, own session only):
- GET /api/sessions/<session_id>/questions
  -> [{"id", "number", "title", "points", "status"}] in position order (number = 1..N)
- GET /api/sessions/<session_id>/questions/<question_id>
  -> question.to_student_dict() (statement, starter_code, sample_tests, hidden_test_count)

RULES (put the session checks in one helper, for example sessions.require_active_session(
session_id, student_id), because US-15, 16 and 18 will reuse it):
- another student's session -> 403. Missing session -> 404.
- session status not 'active' -> 409 "This exam session has ended."
- clock.now() >= deadline_at -> 409 "Time is up." (don't change the status here, US-19 does that)
- question not in this session's exam -> 404
- status: write question_status(session, question) that returns "not_started" for now, with a
  comment that US-16 (snapshots -> "in_progress") and US-18 (submissions -> "submitted") extend it
- NEVER use the teacher to_dict() here. Only to_student_dict().

TESTS (tests/test_session_questions.py):
- the list has numbers 1..N in position order and status "not_started"
- question detail has sample tests and hidden_test_count. json.dumps(response) doesn't contain
  the hidden test's stdin or expected_output (use distinctive strings).
- another student's session -> 403. A question from another exam -> 404.
- after deadline_at (monkeypatch clock.now) -> 409. A submitted session -> 409.
- teacher -> 403, visitor refused
```

---

## 5. Step by step: from prompt to merged PR

Run these in PowerShell inside `AI40A_group3_project_CodeExam`. The example uses **US-06**. Swap in your story's branch name.

### Step 1: start the branch from an up-to-date `dev` (you, before the prompt)

```powershell
git checkout dev
git pull origin dev
git checkout -b US-06
```

`git checkout -b` creates the new branch and switches to it. For a 12-hour story, make the story branch first and the backend branch from it:

```powershell
git checkout -b US-08
git push -u origin US-08
git checkout -b US-08-backend
```

If the branch already exists on GitHub, use `git checkout US-06` then `git pull origin US-06` instead of `-b`.

### Step 2: let the assistant work

1. Activate the venv (`.\venv\Scripts\Activate.ps1`) and make sure MySQL is running, so it can run `pytest`.
2. Paste **4.0 common context**, then the story prompt.
3. Read its plan. If it wants to touch files that have nothing to do with the story, tell it to stop.
4. Let it edit and test until it reports that pytest passes.

### Step 3: check what it changed (you)

```powershell
git status
git diff
```

- `git status` lists every changed (`modified`) and new (`untracked`) file. Make sure each one belongs to this story.
- `git diff` shows the line-by-line changes in files that already existed. Press `q` to exit.
- Check that **no `.env` file, no `venv/` folder and no passwords** are in the list. If you see anything that shouldn't be there, tell the assistant to undo it, or restore one file with `git restore <file>`.

Then run the tests yourself, so you've seen them pass:

```powershell
pytest
```

### Step 4: commit (you)

Add the files **by name**. Use the list the assistant gave you:

```powershell
git add app/models/test_case.py app/models/question.py app/models/exam.py
git add app/controllers/api/test_case_api.py app/routes/api/test_case_api_routes.py
git add tests/test_hidden_tests.py
git status
```

The second `git status` should now list those files under "Changes to be committed". Then:

```powershell
git commit -m "US-06: hidden tests list, student view with hidden count, publish checks"
```

- One story can have several commits (for example one for the model, one for the tests). That's fine.
- Message format: `US-NN: what it does`. **Don't add `Co-Authored-By` or any AI line.**
- Check the commit is yours: `git log -1 --format="%an <%ae>%n%n%B"` should show only your name and message.

### Step 5: push (you)

```powershell
git push -u origin US-06
```

`-u` links your local branch to GitHub, so from now on `git push` alone works. If the push is refused because the branch on GitHub has commits you don't have:

```powershell
git pull origin US-06
pytest
git push
```

### Step 6: open the pull request (you)

1. On GitHub, open the repo. Click **Compare & pull request** on the yellow banner (or **Pull requests → New**).
2. **base: `dev`** ← **compare: `US-06`** (for a 12-hour story: compare `US-08-backend`, base `dev`, which is allowed).
3. Title: `US-06: Add hidden tests`. In the description: what it does, the new endpoints, and "pytest: N passed".
4. Add the other backend person as **Reviewer**.

### Step 7: if GitHub says "This branch has conflicts"

That means `dev` moved on while you worked. Fix it on your branch, never on `dev`:

```powershell
git checkout US-06
git pull origin dev
```

Git lists the conflicting files. Open each one, keep the lines from **both** sides where they belong together, and delete the `<<<<<<<`, `=======` and `>>>>>>>` lines. You can also paste the conflict into the assistant and ask it to resolve it, keeping both sides' changes (it may edit the file, but you run the git commands). Then:

```powershell
git add <each file you fixed>
git commit
pytest
git push
```

`git commit` with no `-m` opens the default "Merge branch 'dev'..." message. Save and close the editor.

### Step 8: merge and clean up

1. Once it's reviewed, click **Merge pull request** on GitHub (you or the reviewer).
2. Locally:
   ```powershell
   git checkout dev
   git pull origin dev
   pytest
   ```
3. Delete the branch if the team agrees (GitHub offers a **Delete branch** button after merging): `git branch -d US-06`.
4. Tell the frontend the endpoints are in `dev`, and tick the boxes in `All_User_Stories_Update.md`.

### Quick card

```powershell
git checkout dev; git pull origin dev; git checkout -b US-NN   # 1. start
# 2. paste 4.0 + story prompt, let the assistant edit and test
git status; git diff; pytest                                    # 3. check
git add <files>; git commit -m "US-NN: ..."                     # 4. commit
git push -u origin US-NN                                        # 5. push
# 6. PR on GitHub: base dev <- US-NN, add reviewer
# 7. conflicts? git pull origin dev, fix, add, commit, push
# 8. merged -> git checkout dev; git pull origin dev
```
